#!/usr/bin/env python3
"""README 用の画像を作る (docs/ 以下)。

  docs/hero.gif     … タスクバーで寝ている猫をクリック → 起きて走り出すまで
  docs/wake.gif     … 起きる演出を大きく
  docs/menu.png     … 右クリックメニュー
  docs/colors.png   … 猫の色 (ライト/ダークのタスクバー)
  docs/frames.png   … 全コマ一覧

タスクバーやメニューは Windows 11 風に描いたイメージ図。猫のアイコンは本物と同じ絵を使う。
"""
import math
import sys
from pathlib import Path

import cairocffi as cairo
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_icons as g  # noqa: E402

DOCS = ROOT / "docs"
FONT = "Noto Sans CJK JP"
SCALE = 2                     # 200% 表示のつもりで描く
ICON = 16 * SCALE             # トレイアイコンの実寸


def surface(w, h):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    return s, cairo.Context(s)


def to_pil(s):
    s.flush()
    im = Image.frombuffer("RGBA", (s.get_width(), s.get_height()), bytes(s.get_data()), "raw", "BGRa", 0, 1)
    return im.convert("RGBA")


def rrect(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()


def text(ctx, s, x, y, size, rgb, weight=cairo.FONT_WEIGHT_NORMAL, anchor="l"):
    ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, weight)
    ctx.set_font_size(size)
    xb, yb, w, h, xa, ya = ctx.text_extents(s)
    if anchor == "r":
        x -= xa
    elif anchor == "c":
        x -= xa / 2
    ctx.set_source_rgb(*rgb)
    ctx.move_to(x, y)
    ctx.show_text(s)
    return xa


def cat_icon(kind, k, color, size=ICON):
    mask = g.render(kind, k, size)
    return g.tint(mask, size, color)


def paste(ctx, im, x, y):
    """PIL 画像 (非乗算 RGBA) を cairo に貼る。"""
    data = bytearray(im.tobytes("raw", "BGRa"))
    s = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, im.width, im.height)
    ctx.set_source_surface(s, x, y)
    ctx.paint()


# --------------------------------------------------------------------------
# デスクトップ右下 (壁紙 + タスクバー)
# --------------------------------------------------------------------------
W, H = 760, 300
TB_H = 48 * SCALE


def wallpaper(ctx, dark):
    grad = cairo.LinearGradient(0, 0, W, H)
    if dark:
        grad.add_color_stop_rgb(0, 0.10, 0.16, 0.30)
        grad.add_color_stop_rgb(0.55, 0.16, 0.29, 0.52)
        grad.add_color_stop_rgb(1, 0.35, 0.52, 0.78)
    else:
        grad.add_color_stop_rgb(0, 0.62, 0.74, 0.90)
        grad.add_color_stop_rgb(1, 0.86, 0.91, 0.97)
    ctx.set_source(grad)
    ctx.paint()
    # ふんわりした光
    for cx, cy, r, a in ((W * 0.72, H * 0.35, 260, 0.20), (W * 0.18, H * 0.8, 200, 0.12)):
        rg = cairo.RadialGradient(cx, cy, 0, cx, cy, r)
        rg.add_color_stop_rgba(0, 1, 1, 1, a)
        rg.add_color_stop_rgba(1, 1, 1, 1, 0)
        ctx.set_source(rg)
        ctx.paint()


TRAY = {}   # 各部品の位置


def taskbar(ctx, dark, hover=False, cat=None):
    y0 = H - TB_H
    ctx.rectangle(0, y0, W, TB_H)
    ctx.set_source_rgba(*((0.12, 0.12, 0.13, 0.96) if dark else (0.93, 0.94, 0.96, 0.96)))
    ctx.fill()
    ctx.rectangle(0, y0, W, 1)
    ctx.set_source_rgba(*((1, 1, 1, 0.08) if dark else (0, 0, 0, 0.08)))
    ctx.fill()
    fg = (1, 1, 1) if dark else (0.1, 0.1, 0.1)
    cy = y0 + TB_H / 2

    # 時計
    right = W - 24
    tw = text(ctx, "14:32", right, cy - 4, 23, fg, anchor="r")
    text(ctx, "2026/12/15", right, cy + 26, 23, fg, anchor="r")
    x = right - 150

    # スピーカー
    ctx.set_source_rgb(*fg)
    sx = x - 10
    ctx.move_to(sx - 16, cy - 6)
    ctx.line_to(sx - 10, cy - 6)
    ctx.line_to(sx - 2, cy - 13)
    ctx.line_to(sx - 2, cy + 13)
    ctx.line_to(sx - 10, cy + 6)
    ctx.line_to(sx - 16, cy + 6)
    ctx.close_path()
    ctx.set_line_width(2.4)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.stroke()
    for r in (8, 14):
        ctx.arc(sx, cy, r, -0.8, 0.8)
        ctx.stroke()
    # Wi-Fi
    wx = x - 64
    for r in (6, 13, 20):
        ctx.new_sub_path()
        ctx.arc(wx, cy + 10, r, math.pi * 1.25, math.pi * 1.75)
        ctx.stroke()
    ctx.arc(wx, cy + 10, 2.4, 0, 2 * math.pi)
    ctx.fill()

    # 猫 (ホバー時は背景を明るく)
    catx = x - 140
    TRAY["cat"] = (catx + ICON / 2, cy)
    if hover:
        rrect(ctx, catx - 14, cy - 30, ICON + 28, 60, 8)
        ctx.set_source_rgba(*((1, 1, 1, 0.10) if dark else (0, 0, 0, 0.06)))
        ctx.fill()
    if cat is not None:
        paste(ctx, cat, catx, cy - ICON / 2)

    # 「^」
    chx = catx - 46
    ctx.set_source_rgb(*fg)
    ctx.set_line_width(2.4)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(chx - 8, cy + 4)
    ctx.line_to(chx, cy - 4)
    ctx.line_to(chx + 8, cy + 4)
    ctx.stroke()

    # 左側にアプリのアイコン風の四角を少し
    for i, col in enumerate(((0.23, 0.50, 0.92), (0.95, 0.70, 0.22), (0.30, 0.72, 0.45), (0.60, 0.42, 0.88))):
        bx = 40 + i * 76
        rrect(ctx, bx, cy - 20, 40, 40, 8)
        ctx.set_source_rgb(*col)
        ctx.fill()


def cursor(ctx, x, y, pressed=False):
    pts = [(0, 0), (0, 34), (8, 26), (14, 40), (20, 37), (14, 24), (25, 24)]
    sc = 0.9 if pressed else 1.0
    ctx.move_to(x + pts[0][0] * sc, y + pts[0][1] * sc)
    for px, py in pts[1:]:
        ctx.line_to(x + px * sc, y + py * sc)
    ctx.close_path()
    ctx.set_source_rgb(1, 1, 1)
    ctx.fill_preserve()
    ctx.set_source_rgb(0, 0, 0)
    ctx.set_line_width(2)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.stroke()


def tooltip(ctx, s, dark):
    cx, cy = TRAY["cat"]
    ctx.select_font_face(FONT)
    ctx.set_font_size(22)
    w = ctx.text_extents(s)[4] + 32
    x = min(cx - w / 2, W - w - 12)
    y = H - TB_H - 66
    rrect(ctx, x, y, w, 50, 8)
    ctx.set_source_rgba(*((0.17, 0.17, 0.18, 0.98) if dark else (0.98, 0.98, 0.98, 0.98)))
    ctx.fill_preserve()
    ctx.set_source_rgba(*((1, 1, 1, 0.12) if dark else (0, 0, 0, 0.12)))
    ctx.set_line_width(1.2)
    ctx.stroke()
    text(ctx, s, x + 16, y + 33, 22, (1, 1, 1) if dark else (0.1, 0.1, 0.1))


def hero_frame(kind, k, hover=False, cur=None, pressed=False, tip=None):
    s, ctx = surface(W, H)
    wallpaper(ctx, True)
    taskbar(ctx, True, hover, cat_icon(kind, k, (255, 255, 255)))
    if tip:
        tooltip(ctx, tip, True)
    if cur:
        cursor(ctx, *cur, pressed)
    return to_pil(s)


def make_hero():
    frames, durs = [], []
    # 位置を取るために一度描く
    hero_frame("sleep", 0)
    cx, cy = TRAY["cat"]
    start = (cx - 230, cy - 150)

    def add(im, ms):
        frames.append(im)
        durs.append(ms)

    for i in range(3):                                   # 寝ている
        add(hero_frame("sleep", i % 2), 700)
    for t in range(1, 9):                                # カーソルが近づく
        f = t / 8
        e = 1 - (1 - f) ** 3
        cur = (start[0] + (cx + 8 - start[0]) * e, start[1] + (cy + 2 - start[1]) * e)
        add(hero_frame("sleep", (t // 5) % 2, hover=t >= 7, cur=cur), 70)
    pos = (cx + 8, cy + 2)                               # 矢印の先がアイコンの右下にかかる
    add(hero_frame("sleep", 1, True, pos, tip="NekoAwake: OFF・おやすみ中（クリックで切り替え）"), 900)
    add(hero_frame("sleep", 1, True, pos, pressed=True), 140)    # クリック
    away = (cx - 200, cy - 130)
    for n, (f, ms) in enumerate(g.WAKE_SEQ):             # 起きる → きょろきょろ → ！ (カーソルは離れていく)
        t = min(1, (n + 1) / 2)
        cur = (pos[0] + (away[0] - pos[0]) * t, pos[1] + (away[1] - pos[1]) * t)
        add(hero_frame("wake", f, n == 0, cur), ms)
    for i in range(30):                                  # 走る
        tip = "NekoAwake: ロック防止 ON（クリックで切り替え）" if i >= 18 else None
        add(hero_frame("run", i % g.N_RUN, cur=away, tip=tip), 110)
    save_gif(DOCS / "hero.gif", frames, durs)


def save_gif(path, frames, durs):
    pal = frames[0].convert("RGB").quantize(colors=255, method=Image.MEDIANCUT)
    q = [f.convert("RGB").quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    q[0].save(path, save_all=True, append_images=q[1:], duration=durs, loop=0, optimize=False, disposal=1)


# --------------------------------------------------------------------------
# 右クリックメニュー
# --------------------------------------------------------------------------
def make_menu():
    MH = 640
    s, ctx = surface(W, MH)
    global H
    oldH, H = H, MH
    wallpaper(ctx, True)
    taskbar(ctx, True, True, cat_icon("run", 2, (255, 255, 255)))
    cx, cy = TRAY["cat"]

    items = [("title", "NekoAwake 1.2"), ("sep",),
             ("item", "ロック防止（ON で猫が走る）", True, True),
             ("item", "強力モード（放置中だけマウスを 1px 動かす）", False, False), ("sep",),
             ("sub", "猫の色"), ("item", "Windows 起動時に自動で起動", True, False), ("sep",),
             ("item", "終了", False, False)]
    fs = 24
    ih, sh = 56, 18
    mw = 600
    mh = 16 + sum(sh if it[0] == "sep" else ih for it in items)
    mx = W - mw - 24
    my = H - TB_H - mh - 14
    # 影
    for i in range(10, 0, -2):
        rrect(ctx, mx - i + 4, my - i + 10, mw + 2 * i - 8, mh + 2 * i - 8, 16 + i)
        ctx.set_source_rgba(0, 0, 0, 0.035)
        ctx.fill()
    rrect(ctx, mx, my, mw, mh, 16)
    ctx.set_source_rgb(0.17, 0.17, 0.18)
    ctx.fill_preserve()
    ctx.set_source_rgba(1, 1, 1, 0.10)
    ctx.set_line_width(1.5)
    ctx.stroke()
    y = my + 8
    for it in items:
        if it[0] == "sep":
            ctx.rectangle(mx + 8, y + sh / 2, mw - 16, 1.5)
            ctx.set_source_rgba(1, 1, 1, 0.12)
            ctx.fill()
            y += sh
            continue
        base = y + ih / 2 + fs * 0.36
        if it[0] == "title":
            text(ctx, it[1], mx + 64, base, fs, (0.55, 0.55, 0.58))
        elif it[0] == "sub":
            text(ctx, it[1], mx + 64, base, fs, (1, 1, 1))
            ctx.set_source_rgb(1, 1, 1)
            ctx.set_line_width(2.2)
            ax = mx + mw - 34
            ctx.move_to(ax - 4, y + ih / 2 - 8)
            ctx.line_to(ax + 4, y + ih / 2)
            ctx.line_to(ax - 4, y + ih / 2 + 8)
            ctx.stroke()
        else:
            _, label, checked, bold = it
            if bold:   # 選択中 (ホバー) の見た目
                rrect(ctx, mx + 6, y + 2, mw - 12, ih - 4, 8)
                ctx.set_source_rgba(1, 1, 1, 0.08)
                ctx.fill()
            if checked:
                ctx.set_source_rgb(1, 1, 1)
                ctx.set_line_width(2.6)
                ctx.set_line_cap(cairo.LINE_CAP_ROUND)
                ctx.move_to(mx + 26, y + ih / 2)
                ctx.line_to(mx + 33, y + ih / 2 + 7)
                ctx.line_to(mx + 46, y + ih / 2 - 8)
                ctx.stroke()
            text(ctx, label, mx + 64, base, fs, (1, 1, 1),
                 cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        y += ih
    cursor(ctx, mx + mw - 70, my + 8 + ih + sh + ih / 2 - 10)
    to_pil(s).save(DOCS / "menu.png")
    H = oldH


# --------------------------------------------------------------------------
# 猫の色
# --------------------------------------------------------------------------
def make_colors():
    colors = [("自動", None), ("白", (255, 255, 255)), ("黒", (28, 28, 28)),
              ("茶トラ", (240, 160, 64)), ("グレー", (150, 156, 164))]
    cw, rh, lw = 120, 92, 150
    w, h = lw + cw * len(colors) + 20, 60 + rh * 2 + 10
    s, ctx = surface(w, h)
    ctx.set_source_rgb(1, 1, 1)
    ctx.paint()
    for i, (name, _) in enumerate(colors):
        text(ctx, name, lw + cw * i + cw / 2, 40, 22, (0.25, 0.25, 0.28), anchor="c")
    for r, (label, bg, autoc) in enumerate((("ダーク", (0.12, 0.12, 0.13), (255, 255, 255)),
                                            ("ライト", (0.93, 0.94, 0.96), (28, 28, 28)))):
        y = 60 + rh * r
        text(ctx, label + "の", 20, y + rh / 2 - 4, 20, (0.25, 0.25, 0.28))
        text(ctx, "タスクバー", 20, y + rh / 2 + 22, 20, (0.25, 0.25, 0.28))
        rrect(ctx, lw - 6, y + 6, cw * len(colors) + 12, rh - 12, 12)
        ctx.set_source_rgb(*bg)
        ctx.fill()
        for i, (_, c) in enumerate(colors):
            paste(ctx, cat_icon("run", 2, c or autoc, 48), lw + cw * i + (cw - 48) / 2, y + (rh - 48) / 2)
    to_pil(s).save(DOCS / "colors.png")


# --------------------------------------------------------------------------
# 全コマ
# --------------------------------------------------------------------------
def make_frames():
    groups = [("寝る（OFF）", [("sleep", k) for k in range(g.N_SLEEP)]),
              ("起きる → きょろきょろ → ！", [("wake", k) for k in range(g.N_WAKE)]),
              ("走る（ON）", [("run", k) for k in range(g.N_RUN)])]
    sz, gap, gg = 96, 10, 34
    n = sum(len(f) for _, f in groups)
    w = 24 + n * (sz + gap) + gg * (len(groups) - 1) + 14
    h = 60 + sz + 30
    s, ctx = surface(w, h)
    ctx.set_source_rgb(0.13, 0.13, 0.15)
    ctx.paint()
    x = 24
    for label, fr in groups:
        text(ctx, label, x, 40, 22, (0.75, 0.75, 0.80))
        for kind, k in fr:
            paste(ctx, cat_icon(kind, k, (255, 255, 255), sz), x, 62)
            x += sz + gap
        x += gg
    to_pil(s).save(DOCS / "frames.png")


def make_wake():
    S, bg = 160, (32, 32, 34)

    def fr(kind, k):
        return g.tint(g.render(kind, k, S), S, (255, 255, 255), bg).convert("RGB")
    frames, durs = [], []
    for i in range(3):
        frames.append(fr("sleep", i % 2))
        durs.append(800)
    for f, ms in g.WAKE_SEQ:
        frames.append(fr("wake", f))
        durs.append(ms)
    for i in range(24):
        frames.append(fr("run", i % g.N_RUN))
        durs.append(110)
    save_gif(DOCS / "wake.gif", frames, durs)


if __name__ == "__main__":
    DOCS.mkdir(exist_ok=True)
    make_hero()
    make_wake()
    make_menu()
    make_colors()
    make_frames()
    for p in sorted(DOCS.iterdir()):
        print(p.name, p.stat().st_size)
