// NekoAwake — 猫が走っているあいだ、PC を自動ロック/スリープさせない常駐ツール
//
//   ・Windows の設定は変更しない。SetThreadExecutionState で「使用中」と伝えるだけ。
//   ・トレイの猫を左クリックで ON/OFF。ON=走る猫、OFF=寝ている猫。
//   ・終了すれば元の挙動に戻る。
//
// ビルド: build.sh を参照 (zig cc でクロスコンパイル)

#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0601
#endif
#include <windows.h>
#include <shellapi.h>
#include <wtsapi32.h>

#include "frames.h"

#define APP_NAME   L"NekoAwake"
#define APP_TITLE  L"NekoAwake 1.2"
#define WND_CLASS  L"NekoAwakeHiddenWindow"
#define MUTEX_NAME L"Local\\NekoAwake.SingleInstance"
#define REG_APP    L"Software\\NekoAwake"
#define REG_RUN    L"Software\\Microsoft\\Windows\\CurrentVersion\\Run"
#define REG_THEME  L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize"

#define WM_TRAY    (WM_APP + 1)     // トレイアイコンからの通知
#define WM_SECOND  (WM_APP + 2)     // 二重起動されたときの通知

#define ANIM_RUN_MS    110          // 走りの 1 コマ
#define ANIM_SLEEP_MS  900          // 寝ているときの 1 コマ
#define KEEP_MS        15000        // 状態の再通知と強力モードの確認間隔
#define IDLE_NUDGE_MS  30000        // 強力モード: これ以上操作がなければマウスを動かす

enum { TIMER_ANIM = 1, TIMER_KEEP, TIMER_RETRY, TIMER_WTS };
enum { IDM_TOGGLE = 100, IDM_STRONG, IDM_STARTUP, IDM_EXIT, IDM_COLOR0 = 200 };
enum { COLOR_AUTO, COLOR_WHITE, COLOR_BLACK, COLOR_ORANGE, COLOR_GRAY, COLOR_COUNT };

static HWND  g_hwnd;
static UINT  g_taskbarCreated;
static HICON g_icons[N_FRAMES];
static int   g_iconSize;            // いま作ってあるアイコンの寸法
static COLORREF g_iconColor;        // いま作ってあるアイコンの色
static int   g_frame;
static int   g_wakeStep = -1;       // 起きる演出の何コマ目か (-1: 演出中でない)
static BOOL  g_trayAdded;
static BOOL  g_swallowUp;           // ダブルクリック 2 回目の UP を無視する

static BOOL  g_enabled = TRUE;      // ロック防止 ON/OFF
static BOOL  g_strong  = FALSE;     // 強力モード
static BOOL  g_locked;              // 画面ロック中
static BOOL  g_disconnected;        // リモート切断・ユーザー切り替えで画面から外れている
static BOOL  g_wtsRegistered;       // ロック/解除の通知を受け取る登録ができたか
#define PAUSED() (g_locked || g_disconnected)
static int   g_color   = COLOR_AUTO;

// ---------------------------------------------------------------- レジストリ

static DWORD RegReadDword(const wchar_t *key, const wchar_t *name, DWORD def)
{
    HKEY h;
    DWORD v = def, cb = sizeof(v), type = 0;
    if (RegOpenKeyExW(HKEY_CURRENT_USER, key, 0, KEY_QUERY_VALUE, &h) != ERROR_SUCCESS)
        return def;
    if (RegQueryValueExW(h, name, NULL, &type, (BYTE *)&v, &cb) != ERROR_SUCCESS || type != REG_DWORD)
        v = def;
    RegCloseKey(h);
    return v;
}

static void RegWriteDword(const wchar_t *name, DWORD v)
{
    HKEY h;
    if (RegCreateKeyExW(HKEY_CURRENT_USER, REG_APP, 0, NULL, 0, KEY_SET_VALUE, NULL, &h, NULL) != ERROR_SUCCESS)
        return;
    RegSetValueExW(h, name, 0, REG_DWORD, (const BYTE *)&v, sizeof(v));
    RegCloseKey(h);
}

static void LoadSettings(void)
{
    g_enabled = RegReadDword(REG_APP, L"Enabled", 1) != 0;
    g_strong  = RegReadDword(REG_APP, L"StrongMode", 0) != 0;
    g_color   = (int)RegReadDword(REG_APP, L"CatColor", COLOR_AUTO);
    if (g_color < 0 || g_color >= COLOR_COUNT)
        g_color = COLOR_AUTO;
}

// ---------------------------------------------------------------- 自動起動 (HKCU の Run キー)

// 「"C:\...\NekoAwake.exe"」の形で自分のパスを返す
static BOOL ExeCommand(wchar_t *buf, DWORD cch)
{
    wchar_t path[1024];
    DWORD n = GetModuleFileNameW(NULL, path, ARRAYSIZE(path));
    if (n == 0 || n >= ARRAYSIZE(path) || n + 3 > cch)
        return FALSE;
    buf[0] = L'"';
    CopyMemory(buf + 1, path, n * sizeof(wchar_t));
    buf[n + 1] = L'"';
    buf[n + 2] = 0;
    return TRUE;
}

static BOOL StartupRead(wchar_t *buf, DWORD cch)
{
    HKEY h;
    DWORD cb = (cch - 1) * sizeof(wchar_t), type = 0;
    BOOL ok = FALSE;
    if (RegOpenKeyExW(HKEY_CURRENT_USER, REG_RUN, 0, KEY_QUERY_VALUE, &h) != ERROR_SUCCESS)
        return FALSE;
    if (RegQueryValueExW(h, APP_NAME, NULL, &type, (BYTE *)buf, &cb) == ERROR_SUCCESS && type == REG_SZ) {
        buf[cb / sizeof(wchar_t)] = 0;
        ok = TRUE;
    }
    RegCloseKey(h);
    return ok;
}

static BOOL StartupIsOn(void)
{
    wchar_t cur[1100];
    return StartupRead(cur, ARRAYSIZE(cur));
}

static void StartupSet(BOOL on)
{
    HKEY h;
    wchar_t cmd[1100];
    if (RegOpenKeyExW(HKEY_CURRENT_USER, REG_RUN, 0, KEY_SET_VALUE, &h) != ERROR_SUCCESS)
        return;
    if (on && ExeCommand(cmd, ARRAYSIZE(cmd)))
        RegSetValueExW(h, APP_NAME, 0, REG_SZ, (const BYTE *)cmd, (lstrlenW(cmd) + 1) * sizeof(wchar_t));
    else if (!on)
        RegDeleteValueW(h, APP_NAME);
    RegCloseKey(h);
}

// exe を別の場所へ移したあとも自動起動が効くように、登録済みならパスを今の場所に直す
static void StartupFixPath(void)
{
    wchar_t cur[1100], cmd[1100];
    if (StartupRead(cur, ARRAYSIZE(cur)) && ExeCommand(cmd, ARRAYSIZE(cmd)) && lstrcmpiW(cur, cmd) != 0)
        StartupSet(TRUE);
}

// ---------------------------------------------------------------- アイコン

static COLORREF CatColor(void)
{
    switch (g_color) {
    case COLOR_WHITE:  return RGB(255, 255, 255);
    case COLOR_BLACK:  return RGB(28, 28, 28);
    case COLOR_ORANGE: return RGB(240, 160, 64);
    case COLOR_GRAY:   return RGB(150, 156, 164);
    }
    // 自動: タスクバーが明るい配色なら黒猫、暗い配色なら白猫
    return RegReadDword(REG_THEME, L"SystemUsesLightTheme", 0) ? RGB(28, 28, 28) : RGB(255, 255, 255);
}

// アルファマスクに色を付けて 32bit アイコンを作る
static HICON MakeIcon(const unsigned char *mask, int s, COLORREF c)
{
    static const BYTE zeros[64 * 8];    // AND マスク (64px まで)。アルファ付きなので全部 0 でよい
    BITMAPV5HEADER bi;
    DWORD *px = NULL;
    HDC dc;
    HBITMAP color, mono;
    ICONINFO ii;
    HICON icon;
    DWORD rgb = ((DWORD)GetRValue(c) << 16) | ((DWORD)GetGValue(c) << 8) | GetBValue(c);
    int i;

    ZeroMemory(&bi, sizeof(bi));
    bi.bV5Size = sizeof(bi);
    bi.bV5Width = s;
    bi.bV5Height = -s;                  // 上から下へ
    bi.bV5Planes = 1;
    bi.bV5BitCount = 32;
    bi.bV5Compression = BI_BITFIELDS;
    bi.bV5RedMask   = 0x00FF0000;
    bi.bV5GreenMask = 0x0000FF00;
    bi.bV5BlueMask  = 0x000000FF;
    bi.bV5AlphaMask = 0xFF000000;

    dc = GetDC(NULL);
    color = CreateDIBSection(dc, (BITMAPINFO *)&bi, DIB_RGB_COLORS, (void **)&px, NULL, 0);
    ReleaseDC(NULL, dc);
    if (!color || !px)
        return NULL;
    for (i = 0; i < s * s; i++)
        px[i] = ((DWORD)mask[i] << 24) | rgb;   // アイコンは非乗算アルファ

    mono = CreateBitmap(s, s, 1, 1, zeros);
    ZeroMemory(&ii, sizeof(ii));
    ii.fIcon = TRUE;
    ii.hbmMask = mono;
    ii.hbmColor = color;
    icon = CreateIconIndirect(&ii);
    DeleteObject(color);
    DeleteObject(mono);
    return icon;
}

static void TrayUpdate(UINT flags);

// 画面の拡大率と配色に合ったアイコン一式を用意する。変化がなければ何もしない
static void RefreshIcons(BOOL force)
{
    int want = GetSystemMetrics(SM_CXSMICON), idx = N_SIZES - 1, i;
    COLORREF c = CatColor();
    HICON old[N_FRAMES];

    for (i = 0; i < N_SIZES; i++) {
        if (kSizes[i] >= want) { idx = i; break; }
    }
    if (!force && kSizes[idx] == g_iconSize && c == g_iconColor)
        return;

    for (i = 0; i < N_FRAMES; i++) {
        old[i] = g_icons[i];
        g_icons[i] = MakeIcon(kMasks[idx][i], kSizes[idx], c);
    }
    g_iconSize = kSizes[idx];
    g_iconColor = c;
    TrayUpdate(NIF_ICON);               // 先に新しい絵へ差し替えてから古い方を捨てる
    for (i = 0; i < N_FRAMES; i++) {
        if (old[i]) DestroyIcon(old[i]);
    }
}

// ---------------------------------------------------------------- トレイ

static void TrayFill(NOTIFYICONDATAW *n, UINT flags)
{
    ZeroMemory(n, sizeof(*n));
    n->cbSize = sizeof(*n);
    n->hWnd = g_hwnd;
    n->uID = 1;
    n->uFlags = flags;
    n->uCallbackMessage = WM_TRAY;
    n->hIcon = g_icons[g_frame];
    lstrcpynW(n->szTip,
              g_enabled ? L"NekoAwake: ロック防止 ON（クリックで切り替え）"
                        : L"NekoAwake: OFF・おやすみ中（クリックで切り替え）",
              ARRAYSIZE(n->szTip));
}

static void TrayAdd(void)
{
    NOTIFYICONDATAW n;
    TrayFill(&n, NIF_MESSAGE | NIF_ICON | NIF_TIP);
    g_trayAdded = Shell_NotifyIconW(NIM_ADD, &n);
    if (g_trayAdded)
        KillTimer(g_hwnd, TIMER_RETRY);
    else
        SetTimer(g_hwnd, TIMER_RETRY, 2000, NULL);  // ログオン直後などタスクバーが未準備のとき
}

static void TrayUpdate(UINT flags)
{
    NOTIFYICONDATAW n;
    if (!g_trayAdded)
        return;
    TrayFill(&n, flags);
    Shell_NotifyIconW(NIM_MODIFY, &n);
}

static void TrayRemove(void)
{
    NOTIFYICONDATAW n;
    if (!g_trayAdded)
        return;
    TrayFill(&n, 0);
    Shell_NotifyIconW(NIM_DELETE, &n);
    g_trayAdded = FALSE;
}

static void Balloon(const wchar_t *title, const wchar_t *text)
{
    NOTIFYICONDATAW n;
    if (!g_trayAdded)
        return;
    TrayFill(&n, NIF_INFO);
    lstrcpynW(n.szInfoTitle, title, ARRAYSIZE(n.szInfoTitle));
    lstrcpynW(n.szInfo, text, ARRAYSIZE(n.szInfo));
    n.dwInfoFlags = NIIF_INFO;
    Shell_NotifyIconW(NIM_MODIFY, &n);
}

// ---------------------------------------------------------------- ロック防止の本体

// 「このスレッドは画面とシステムを使用中」と Windows に伝える / 取り下げる。
// 設定は書き換えないので、OFF にするかアプリを終了すれば元の挙動に戻る。
// ロック中は ON でも取り下げるので、ロック画面は Windows の設定どおり消灯する。
static void AssertAwake(void)
{
    SetThreadExecutionState(g_enabled && !PAUSED()
                                ? (ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)
                                : ES_CONTINUOUS);
}

// 強力モード: 一定時間操作がないときだけ、マウスを 1px 動かしてすぐ戻す
static void NudgeIfIdle(void)
{
    LASTINPUTINFO li;
    INPUT in[2];
    POINT pt;
    LONG dx = 1;

    li.cbSize = sizeof(li);
    if (!GetLastInputInfo(&li) || GetTickCount() - li.dwTime < IDLE_NUDGE_MS)
        return;
    if (GetCursorPos(&pt) && pt.x > GetSystemMetrics(SM_XVIRTUALSCREEN))
        dx = -1;                        // 画面の端で押し戻されてずれないよう、動ける向きへ
    ZeroMemory(in, sizeof(in));
    in[0].type = INPUT_MOUSE;
    in[0].mi.dx = dx;
    in[0].mi.dwFlags = MOUSEEVENTF_MOVE;
    in[1].type = INPUT_MOUSE;
    in[1].mi.dx = -dx;
    in[1].mi.dwFlags = MOUSEEVENTF_MOVE;
    SendInput(2, in, sizeof(INPUT));
}

// wake=TRUE なら、寝ている猫が起きてきょろきょろしてから走り出す。
// ロック防止そのものは演出を待たずにすぐ有効になる
static void ApplyState(BOOL wake)
{
    AssertAwake();
    if (PAUSED()) {                 // ロック中: 何もしない (アニメも強力モードも止める)
        g_wakeStep = -1;
        g_frame = N_RUN;
        KillTimer(g_hwnd, TIMER_ANIM);
        KillTimer(g_hwnd, TIMER_KEEP);
        TrayUpdate(NIF_ICON | NIF_TIP);
        return;
    }
    if (g_enabled && wake) {
        g_wakeStep = 0;
        g_frame = kWakeFrame[0];
        SetTimer(g_hwnd, TIMER_ANIM, kWakeMs[0], NULL);
    } else {
        g_wakeStep = -1;
        g_frame = g_enabled ? 0 : N_RUN;
        SetTimer(g_hwnd, TIMER_ANIM, g_enabled ? ANIM_RUN_MS : ANIM_SLEEP_MS, NULL);
    }
    if (g_enabled)
        SetTimer(g_hwnd, TIMER_KEEP, KEEP_MS, NULL);
    else
        KillTimer(g_hwnd, TIMER_KEEP);
    TrayUpdate(NIF_ICON | NIF_TIP);
}

static void Toggle(void)
{
    g_enabled = !g_enabled;
    RegWriteDword(L"Enabled", g_enabled);
    ApplyState(g_enabled);
}

// ロック/解除の通知を受け取る。ログオン直後はサービスが準備中で失敗することがあるので再試行する
static void RegisterSessionEvents(void)
{
    g_wtsRegistered = WTSRegisterSessionNotification(g_hwnd, NOTIFY_FOR_THIS_SESSION);
    if (g_wtsRegistered)
        KillTimer(g_hwnd, TIMER_WTS);
    else
        SetTimer(g_hwnd, TIMER_WTS, 3000, NULL);
}

static void OnSessionChange(WPARAM ev)
{
    BOOL was = PAUSED();
    switch (ev) {
    case WTS_SESSION_LOCK:      g_locked = TRUE;        break;
    case WTS_SESSION_UNLOCK:    g_locked = FALSE;       break;
    case WTS_CONSOLE_DISCONNECT:
    case WTS_REMOTE_DISCONNECT: g_disconnected = TRUE;  break;
    case WTS_CONSOLE_CONNECT:
    case WTS_REMOTE_CONNECT:    g_disconnected = FALSE; break;
    default: return;
    }
    if (was != PAUSED())
        ApplyState(!PAUSED());      // 解除されたら、起きてきょろきょろしてから走り出す
}

// ---------------------------------------------------------------- メニュー

static void OnCommand(UINT id)
{
    switch (id) {
    case IDM_TOGGLE:
        Toggle();
        break;
    case IDM_STRONG:
        g_strong = !g_strong;
        RegWriteDword(L"StrongMode", g_strong);
        break;
    case IDM_STARTUP:
        StartupSet(!StartupIsOn());
        break;
    case IDM_EXIT:
        DestroyWindow(g_hwnd);
        break;
    default:
        if (id >= IDM_COLOR0 && id < IDM_COLOR0 + COLOR_COUNT) {
            g_color = (int)(id - IDM_COLOR0);
            RegWriteDword(L"CatColor", (DWORD)g_color);
            RefreshIcons(FALSE);
        }
    }
}

static void ShowMenu(void)
{
    static const wchar_t *const colorNames[COLOR_COUNT] = {
        L"自動（タスクバーに合わせる）", L"白", L"黒", L"茶トラ", L"グレー",
    };
    HMENU menu = CreatePopupMenu(), colors = CreatePopupMenu();
    POINT pt;
    UINT cmd;
    int i;

    AppendMenuW(menu, MF_STRING | MF_GRAYED, 0, APP_TITLE);
    AppendMenuW(menu, MF_SEPARATOR, 0, NULL);
    AppendMenuW(menu, MF_STRING | (g_enabled ? MF_CHECKED : 0), IDM_TOGGLE, L"ロック防止（ON で猫が走る）");
    AppendMenuW(menu, MF_STRING | (g_strong ? MF_CHECKED : 0), IDM_STRONG,
                L"強力モード（放置中だけマウスを 1px 動かす）");
    AppendMenuW(menu, MF_SEPARATOR, 0, NULL);
    for (i = 0; i < COLOR_COUNT; i++)
        AppendMenuW(colors, MF_STRING, IDM_COLOR0 + i, colorNames[i]);
    CheckMenuRadioItem(colors, IDM_COLOR0, IDM_COLOR0 + COLOR_COUNT - 1, IDM_COLOR0 + g_color, MF_BYCOMMAND);
    AppendMenuW(menu, MF_POPUP, (UINT_PTR)colors, L"猫の色");
    AppendMenuW(menu, MF_STRING | (StartupIsOn() ? MF_CHECKED : 0), IDM_STARTUP, L"Windows 起動時に自動で起動");
    AppendMenuW(menu, MF_SEPARATOR, 0, NULL);
    AppendMenuW(menu, MF_STRING, IDM_EXIT, L"終了");
    SetMenuDefaultItem(menu, IDM_TOGGLE, FALSE);

    GetCursorPos(&pt);
    SetForegroundWindow(g_hwnd);        // これがないとメニュー外クリックで閉じない
    cmd = (UINT)TrackPopupMenu(menu, TPM_RETURNCMD | TPM_NONOTIFY | TPM_RIGHTBUTTON, pt.x, pt.y, 0, g_hwnd, NULL);
    PostMessageW(g_hwnd, WM_NULL, 0, 0);
    DestroyMenu(menu);                  // サブメニューも一緒に破棄される
    if (cmd)
        OnCommand(cmd);
}

// ---------------------------------------------------------------- ウィンドウ

static LRESULT CALLBACK WndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp)
{
    switch (msg) {
    case WM_TRAY:
        switch (LOWORD(lp)) {
        case WM_LBUTTONDBLCLK:
            g_swallowUp = TRUE;         // ダブルクリックでも切り替えは 1 回だけ
            break;
        case WM_LBUTTONUP:
            if (g_swallowUp)
                g_swallowUp = FALSE;
            else
                Toggle();
            break;
        case WM_RBUTTONUP:
        case WM_CONTEXTMENU:
            ShowMenu();
            break;
        }
        return 0;

    case WM_TIMER:
        switch (wp) {
        case TIMER_ANIM:
            if (g_wakeStep >= 0) {
                if (++g_wakeStep < WAKE_STEPS) {
                    g_frame = kWakeFrame[g_wakeStep];
                    SetTimer(hwnd, TIMER_ANIM, kWakeMs[g_wakeStep], NULL);
                } else {            // 演出おわり → 走り出す
                    g_wakeStep = -1;
                    g_frame = 0;
                    SetTimer(hwnd, TIMER_ANIM, ANIM_RUN_MS, NULL);
                }
            } else if (g_enabled)
                g_frame = (g_frame + 1) % N_RUN;
            else
                g_frame = N_RUN + (g_frame - N_RUN + 1) % N_SLEEP;
            TrayUpdate(NIF_ICON);
            break;
        case TIMER_KEEP:
            AssertAwake();
            if (g_strong)
                NudgeIfIdle();
            break;
        case TIMER_RETRY:
            TrayAdd();
            break;
        case TIMER_WTS:
            RegisterSessionEvents();
            break;
        }
        return 0;

    case WM_WTSSESSION_CHANGE:
        OnSessionChange(wp);
        return 0;

    case WM_SETTINGCHANGE:              // 配色 (ライト/ダーク) の変更
    case WM_DISPLAYCHANGE:              // 解像度・拡大率の変更
        RefreshIcons(FALSE);
        return 0;

    case WM_SECOND:
        Balloon(APP_NAME, L"すでに起動しています。猫のアイコンをクリックで ON/OFF できます。");
        return 0;

    case WM_DESTROY:
        KillTimer(hwnd, TIMER_ANIM);
        KillTimer(hwnd, TIMER_KEEP);
        KillTimer(hwnd, TIMER_RETRY);
        KillTimer(hwnd, TIMER_WTS);
        if (g_wtsRegistered)
            WTSUnRegisterSessionNotification(hwnd);
        TrayRemove();
        SetThreadExecutionState(ES_CONTINUOUS);     // 「使用中」を取り下げる
        PostQuitMessage(0);
        return 0;
    }
    if (msg == g_taskbarCreated && g_taskbarCreated) {
        g_trayAdded = FALSE;            // エクスプローラーが再起動したら登録し直す
        TrayAdd();
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

int WINAPI WinMain(HINSTANCE inst, HINSTANCE prev, LPSTR cmdline, int show)
{
    HANDLE mutex;
    WNDCLASSEXW wc;
    MSG msg;
    int i;
    (void)prev; (void)cmdline; (void)show;

    mutex = CreateMutexW(NULL, FALSE, MUTEX_NAME);
    if (mutex && GetLastError() == ERROR_ALREADY_EXISTS) {
        HWND other = FindWindowW(WND_CLASS, NULL);
        if (other)
            PostMessageW(other, WM_SECOND, 0, 0);
        return 0;
    }

    ZeroMemory(&wc, sizeof(wc));
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = WndProc;
    wc.hInstance = inst;
    wc.lpszClassName = WND_CLASS;
    if (!RegisterClassExW(&wc))
        return 1;
    // 表示しない通常ウィンドウ (メッセージ専用ウィンドウだと配色変更などの通知が届かない)
    g_hwnd = CreateWindowExW(WS_EX_TOOLWINDOW, WND_CLASS, APP_NAME, WS_POPUP, 0, 0, 0, 0, NULL, NULL, inst, NULL);
    if (!g_hwnd)
        return 1;
    g_taskbarCreated = RegisterWindowMessageW(L"TaskbarCreated");
    RegisterSessionEvents();

    LoadSettings();
    StartupFixPath();
    g_frame = g_enabled ? 0 : N_RUN;
    RefreshIcons(TRUE);
    TrayAdd();
    ApplyState(FALSE);              // 起動直後は演出なしで、いきなり今の状態から

    if (!RegReadDword(REG_APP, L"Welcomed", 0)) {
        RegWriteDword(L"Welcomed", 1);
        Balloon(APP_NAME, L"常駐しました。猫をクリックで ON/OFF、右クリックでメニューです。"
                          L"アイコンが見えないときはタスクバーの「^」の中にいます。");
    }

    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }

    for (i = 0; i < N_FRAMES; i++) {
        if (g_icons[i]) DestroyIcon(g_icons[i]);
    }
    if (mutex)
        CloseHandle(mutex);
    return 0;
}
