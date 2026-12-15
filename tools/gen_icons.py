#!/usr/bin/env python3
"""NekoAwake のアイコン素材を生成する。

  src/frames.h   … トレイ用アニメーションのアルファマスク (実行時に着色)
  res/app.ico    … exe 用アイコン
  build/preview.png … 目視確認用

猫の絵はすべてこのスクリプトで描いたオリジナル。
"""
import math
import struct
import sys
from pathlib import Path

import cairocffi as cairo
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SIZES = [16, 20, 24, 28, 32, 40, 48, 64]   # 100%〜400% のトレイアイコン寸法
N_RUN = 6                                   # 走りのコマ数
N_SLEEP = 2                                 # 寝ているときのコマ数
N_WAKE = 5                                  # 起きる〜きょろきょろ〜「！」のコマ数
# 起きる演出の順番 (起きるコマの番号, 表示ミリ秒)。最後のあと走り出す
WAKE_SEQ = [(0, 420), (1, 300), (2, 380), (3, 380), (2, 300), (3, 300), (1, 220), (4, 420)]
BOX = 32.0                                  # 論理キャンバス


def rad(d):
    return d * math.pi / 180.0


def polar(origin, angle_from_down, length):
    """真下を 0°、進行方向 (右) を正とした角度で origin から伸ばした点。"""
    a = rad(angle_from_down)
    return (origin[0] + math.sin(a) * length, origin[1] + math.cos(a) * length)


def stroke_path(ctx, pts, width):
    ctx.set_line_width(width)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.move_to(*pts[0])
    for p in pts[1:]:
        ctx.line_to(*p)
    ctx.stroke()


def circle(ctx, c, r):
    ctx.new_sub_path()
    ctx.arc(c[0], c[1], r, 0, 2 * math.pi)
    ctx.fill()


def triangle(ctx, a, b, c):
    ctx.move_to(*a)
    ctx.line_to(*b)
    ctx.line_to(*c)
    ctx.close_path()
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_width(0.7)
    ctx.fill_preserve()
    ctx.stroke()


# --------------------------------------------------------------------------
# 走る猫 (右向き)。t=0 で伸びきり、t=0.5 で縮みきるギャロップ。
# --------------------------------------------------------------------------
def draw_run(ctx, t, thin, eye_r):
    s = math.cos(2 * math.pi * t)            # +1: 伸び, -1: 縮み
    u = (1 - s) / 2                          # 0: 伸び, 1: 縮み
    bob = -0.9 * math.sin(2 * math.pi * t + 0.6)

    hip = (9.0 + 1.6 * u, 15.2 + bob - 0.6 * u)
    sho = (21.6 - 1.4 * u, 15.4 + bob + 0.3 * u)
    arch = 1.2 + 2.3 * u                      # 縮むと背中が丸くなる

    # しっぽ
    tb = (hip[0] - 2.2, hip[1] - 1.6)
    lift = 3.5 + 4.5 * u + 1.2 * math.sin(2 * math.pi * t + 1.0)
    ctx.set_line_width(thin * 1.05)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(*tb)
    ctx.curve_to(tb[0] - 3.5, tb[1] + 0.8 - 0.4 * lift,
                 tb[0] - 6.0, tb[1] + 1.0 - 0.6 * lift,
                 tb[0] - 7.6 + 1.8 * u, tb[1] - lift)
    ctx.stroke()

    def leg(origin, upper_deg, lower_deg, l1=4.3, l2=4.6):
        knee = polar(origin, upper_deg, l1)
        paw = polar(knee, lower_deg, l2)
        stroke_path(ctx, [origin, knee, paw], thin)

    def front(tt):
        c = math.cos(2 * math.pi * tt)
        up = 37 * c + 25                      # 伸び: 前へ 62° / 縮み: 後ろへ 12°
        return up, up - 12 * (1 - c) / 2

    def hind(tt):
        c = math.cos(2 * math.pi * tt)
        up = -37 * c - 15                     # 伸び: 後ろへ 52° / 縮み: 前へ 22°
        return up, up - 3 - 11 * c

    fo = (sho[0] + 0.3, sho[1] + 1.6)
    ho = (hip[0] - 0.2, hip[1] + 1.6)
    for dt in (-0.11, 0.0):                  # 奥の脚 → 手前の脚
        leg(fo, *front(t + dt))
        leg(ho, *hind(t + dt))

    # 胴
    ctx.set_line_width(6.6)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    mid = ((hip[0] + sho[0]) / 2, (hip[1] + sho[1]) / 2 - arch)
    ctx.move_to(*hip)
    ctx.curve_to(mid[0] - 2.5, mid[1], mid[0] + 2.5, mid[1], *sho)
    ctx.stroke()
    circle(ctx, hip, 3.7)
    circle(ctx, sho, 3.6)

    # 首と頭
    head = (sho[0] + 4.6 - 0.9 * u, sho[1] - 3.3 - 1.3 * u)
    stroke_path(ctx, [sho, head], 4.6)
    hr = 3.9
    circle(ctx, head, hr)
    circle(ctx, (head[0] + 2.7, head[1] + 1.3), 1.9)          # 鼻先
    tilt = -0.9 * (1 - u)                                      # 伸びると耳が寝る
    triangle(ctx, (head[0] - 3.4, head[1] - 1.2), (head[0] - 2.6 + tilt, head[1] - 6.6),
             (head[0] - 0.2, head[1] - 3.3))
    triangle(ctx, (head[0] - 0.9, head[1] - 3.2), (head[0] + 1.2 + tilt, head[1] - 6.9),
             (head[0] + 2.8, head[1] - 2.4))

    # 目 (くり抜き)
    if eye_r > 0:
        ctx.set_operator(cairo.OPERATOR_CLEAR)
        circle(ctx, (head[0] + 1.5, head[1] - 0.5), eye_r)
        ctx.set_operator(cairo.OPERATOR_OVER)


def run_transform():
    """全コマの外接矩形から、キャンバスに収める共通の拡大率と平行移動を求める。"""
    x0 = y0 = 1e9
    x1 = y1 = -1e9
    for k in range(N_RUN):
        rec = cairo.RecordingSurface(cairo.CONTENT_COLOR_ALPHA, None)
        c = cairo.Context(rec)
        draw_run(c, k / N_RUN, 2.3, 0)
        x, y, w, h = rec.ink_extents()
        x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x + w), max(y1, y + h)
    scale = min((BOX - 1.0) / (x1 - x0), (BOX - 6.0) / (y1 - y0))
    tx = (BOX - (x1 - x0) * scale) / 2 - x0 * scale
    ty = (BOX - 3.0) - y1 * scale             # 足元を y=29 にそろえる
    return scale, tx, ty


# --------------------------------------------------------------------------
# 丸くなって寝ている猫
# --------------------------------------------------------------------------
def draw_sleep(ctx, k, thin, gap):
    breathe = 0.5 * k
    top = 16.6 - breathe
    # 体 (底が平らな山形)
    ctx.move_to(2.6, 28.6)
    ctx.curve_to(1.4, 22.5, 6.5, top, 15.0, top)
    ctx.curve_to(23.5, top, 30.2, 21.5, 29.4, 28.6)
    ctx.close_path()
    ctx.fill()

    # しっぽ (体の前に巻きつく) を隙間で表現
    ctx.set_operator(cairo.OPERATOR_CLEAR)
    ctx.set_line_width(gap)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(3.4, 25.6)
    ctx.curve_to(8.0, 25.2, 13.0, 25.6, 16.6, 27.2)
    ctx.stroke()

    # 頭: まわりを少しくり抜いてから描く
    head = (22.6, 22.9)
    hr = 5.0
    ctx.new_sub_path()
    ctx.arc(head[0], head[1], hr + gap, 0, 2 * math.pi)
    ctx.fill()
    for a, tip, b in (((head[0] - 4.9, head[1] - 1.6), (head[0] - 4.4, head[1] - 7.6), (head[0] - 0.6, head[1] - 4.6)),
                      ((head[0] + 0.6, head[1] - 4.6), (head[0] + 4.4, head[1] - 7.6), (head[0] + 4.9, head[1] - 1.6))):
        ctx.move_to(*a)
        ctx.line_to(*tip)
        ctx.line_to(*b)
        ctx.close_path()
        ctx.set_line_width(0.7 + 2 * gap)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.fill_preserve()
        ctx.stroke()
    ctx.set_operator(cairo.OPERATOR_OVER)
    ctx.rectangle(0, 0, BOX, 28.6)            # 底より下にはみ出さない
    ctx.clip()
    circle(ctx, head, hr)
    triangle(ctx, (head[0] - 4.7, head[1] - 1.6), (head[0] - 4.2, head[1] - 7.2), (head[0] - 0.8, head[1] - 4.5))
    triangle(ctx, (head[0] + 0.8, head[1] - 4.5), (head[0] + 4.2, head[1] - 7.2), (head[0] + 4.7, head[1] - 1.6))
    ctx.reset_clip()

    # 閉じた目
    ctx.set_operator(cairo.OPERATOR_CLEAR)
    ctx.set_line_width(max(0.8, gap * 0.9))
    for ex in (-2.2, 2.2):
        ctx.new_sub_path()
        ctx.arc(head[0] + ex, head[1] + 0.2, 1.25, rad(20), rad(160))
        ctx.stroke()
    ctx.set_operator(cairo.OPERATOR_OVER)

    # Z
    def zed(x, y, sz):
        ctx.set_line_width(thin * 0.62)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.move_to(x, y)
        ctx.line_to(x + sz, y)
        ctx.line_to(x, y + sz)
        ctx.line_to(x + sz, y + sz)
        ctx.stroke()

    zed(8.2, 9.2, 3.6)
    if k == 1:
        zed(14.2, 3.2, 4.8)


# --------------------------------------------------------------------------
# 起きる猫
#   0: 寝た姿勢のまま顔を上げて目を開ける
#   1: 座って正面   2: 座って左を見る   3: 座って右を見る   4: 「！」
# --------------------------------------------------------------------------
def cat_head(ctx, head, hr, look, eye_r, gap):
    """look: -1=左, 0=正面, +1=右。耳・鼻先・目の位置で向きを表す。"""
    sh = 2.0 * look                           # 向いた側へ寄せる
    circle(ctx, (head[0] + sh * 0.4, head[1]), hr)
    if look:
        circle(ctx, (head[0] + sh * 0.4 + look * (hr - 0.1), head[1] + 1.4), 2.3)   # 鼻先
    el = (head[0] - 4.7 + sh * 0.6, head[1] - 1.6)
    triangle(ctx, el, (head[0] - 4.2 + sh, head[1] - 7.4), (head[0] - 0.8 + sh, head[1] - 4.5))
    triangle(ctx, (head[0] + 0.8 + sh, head[1] - 4.5), (head[0] + 4.2 + sh, head[1] - 7.4),
             (head[0] + 4.7 + sh * 0.6, head[1] - 1.6))
    ctx.set_operator(cairo.OPERATOR_CLEAR)
    if look == 0:
        for ex in (-2.0, 2.0):
            circle(ctx, (head[0] + ex, head[1] + 0.1), eye_r)
    else:
        circle(ctx, (head[0] + sh * 0.4 + look * 2.6, head[1] - 0.4), eye_r * 1.08)
    ctx.set_operator(cairo.OPERATOR_OVER)


def draw_wake(ctx, k, thin, gap, eye_r):
    ground = 28.6
    if k == 0:
        # 寝ているときと同じ山形の体 + 起こした頭
        ctx.move_to(2.6, ground)
        ctx.curve_to(1.4, 22.5, 6.5, 16.6, 15.0, 16.6)
        ctx.curve_to(23.5, 16.6, 30.2, 21.5, 29.4, ground)
        ctx.close_path()
        ctx.fill()
        ctx.set_operator(cairo.OPERATOR_CLEAR)  # しっぽの線
        ctx.set_line_width(gap)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.move_to(3.4, 25.6)
        ctx.curve_to(8.0, 25.2, 13.0, 25.6, 16.6, 27.2)
        ctx.stroke()
        head = (21.8, 16.0)
        ctx.new_sub_path()
        ctx.arc(head[0], head[1] + 0.3, 5.0 + gap, rad(200), rad(340))
        ctx.close_path()
        ctx.fill()
        ctx.set_operator(cairo.OPERATOR_OVER)
        cat_head(ctx, head, 5.0, 0, eye_r, gap)
        return

    # 座った猫 (右向きの横から)
    look = {1: 0, 2: -1, 3: 1, 4: 0}[k]
    alert = k == 4
    ctx.move_to(8.0, ground)                  # 胴と後ろ足
    ctx.curve_to(4.6, 22.0, 9.0, 15.6, 15.4, 14.2)
    ctx.line_to(20.4, 13.4)
    ctx.curve_to(22.0, 18.5, 21.6, 23.5, 21.6, ground)
    ctx.close_path()
    ctx.fill()
    circle(ctx, (11.6, 24.4), 4.8)            # 後ろ足のもも
    ctx.rectangle(7.2, 24.4, 9.0, ground - 24.4)
    ctx.fill()
    ctx.set_operator(cairo.OPERATOR_CLEAR)    # 前足と体のすき間
    ctx.set_line_width(gap)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(17.6, 21.0)
    ctx.line_to(17.8, ground + 1)
    ctx.stroke()
    ctx.set_operator(cairo.OPERATOR_OVER)
    # しっぽ: 地面を這って前に回す
    ctx.set_line_width(thin * 1.05)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(8.2, ground - 1.0)
    ctx.curve_to(4.0, ground - 0.6, 1.6, ground - 1.4, 2.4, ground - 5.6)
    ctx.stroke()
    # 頭 (首まわりを少しくり抜いて輪郭を出す)
    head = (19.2, 9.6 - (0.8 if alert else 0))
    ctx.set_operator(cairo.OPERATOR_CLEAR)
    ctx.new_sub_path()
    ctx.arc(head[0] + 2.0 * look * 0.4, head[1], 5.0 + gap, rad(110), rad(250))
    ctx.close_path()
    ctx.fill()
    ctx.set_operator(cairo.OPERATOR_OVER)
    cat_head(ctx, head, 5.0, look, eye_r, gap)
    if alert:                                 # 「！」
        ctx.set_line_width(thin * 0.95)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.move_to(6.6, 2.6)
        ctx.line_to(6.6, 9.4)
        ctx.stroke()
        circle(ctx, (6.6, 13.2), thin * 0.55)


# --------------------------------------------------------------------------
def render(kind, k, size):
    """size×size のアルファマスク (bytes) を返す。"""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surf)
    ctx.scale(size / BOX, size / BOX)
    ctx.set_source_rgba(1, 1, 1, 1)
    px = BOX / size                           # 1 ピクセルの論理長
    thin = max(2.3, 1.7 * px)                 # 細い線は最低 1.7px を確保
    if kind == "run":
        sc, tx, ty = RUN_TF
        ctx.translate(tx, ty)
        ctx.scale(sc, sc)
        draw_run(ctx, k / N_RUN, thin / sc, max(0.85, 0.62 * px) / sc)
    elif kind == "wake":
        draw_wake(ctx, k, thin, max(0.9, 0.75 * px), max(0.95, 0.62 * px))
    else:
        draw_sleep(ctx, k, thin, max(0.9, 0.75 * px))
    surf.flush()
    raw = bytes(surf.get_data())
    return raw[3::4]


def tint(mask, size, rgb, bg=None):
    im = Image.new("RGBA", (size, size), rgb + (0,))
    im.putalpha(Image.frombytes("L", (size, size), mask))
    if bg is None:
        return im
    out = Image.new("RGBA", (size, size), bg + (255,))
    out.alpha_composite(im)
    return out


def write_header(frames):
    out = ["// 自動生成: tools/gen_icons.py — 手で編集しない", "#pragma once", "",
           f"#define N_RUN {N_RUN}", f"#define N_SLEEP {N_SLEEP}",
           f"#define N_WAKE {N_WAKE}", f"#define N_FRAMES {N_RUN + N_SLEEP + N_WAKE}",
           f"#define N_SIZES {len(SIZES)}", f"#define WAKE_STEPS {len(WAKE_SEQ)}", "",
           "// 起きる演出: 表示するコマ (kMasks の添字) と表示ミリ秒",
           "static const int kWakeFrame[WAKE_STEPS] = {" + ", ".join(str(N_RUN + N_SLEEP + f) for f, _ in WAKE_SEQ) + "};",
           "static const int kWakeMs[WAKE_STEPS] = {" + ", ".join(str(ms) for _, ms in WAKE_SEQ) + "};", "",
           "static const int kSizes[N_SIZES] = {" + ", ".join(map(str, SIZES)) + "};", ""]
    for si, size in enumerate(SIZES):
        for fi, mask in enumerate(frames[size]):
            out.append(f"static const unsigned char kMask_{size}_{fi}[{size * size}] = {{")
            for i in range(0, len(mask), 24):
                out.append("  " + ",".join(str(b) for b in mask[i:i + 24]) + ",")
            out.append("};")
    out.append("")
    out.append("// [サイズ][コマ]: 先頭 N_RUN 個が走り、続く N_SLEEP 個が寝ているコマ")
    out.append("static const unsigned char *const kMasks[N_SIZES][N_FRAMES] = {")
    for size in SIZES:
        out.append("  {" + ", ".join(f"kMask_{size}_{fi}" for fi in range(N_RUN + N_SLEEP + N_WAKE)) + "},")
    out.append("};")
    (ROOT / "src" / "frames.h").write_text("\n".join(out) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------
# exe 用アイコン: 紺の角丸にクリーム色の走る猫
# --------------------------------------------------------------------------
def app_icon(size):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surf)
    ctx.scale(size / BOX, size / BOX)
    r, m = 7.0, 1.0
    ctx.new_sub_path()
    ctx.arc(BOX - m - r, m + r, r, -math.pi / 2, 0)
    ctx.arc(BOX - m - r, BOX - m - r, r, 0, math.pi / 2)
    ctx.arc(m + r, BOX - m - r, r, math.pi / 2, math.pi)
    ctx.arc(m + r, m + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()
    grad = cairo.LinearGradient(0, 0, 0, BOX)
    grad.add_color_stop_rgb(0, 0.23, 0.31, 0.50)
    grad.add_color_stop_rgb(1, 0.13, 0.18, 0.31)
    ctx.set_source(grad)
    ctx.fill()

    # 猫は別レイヤーに描いてから載せる (目のくり抜きが背景まで抜けないように)
    px = BOX / size
    ctx.push_group()
    ctx.set_source_rgb(1.0, 0.93, 0.80)
    sc, tx, ty = RUN_TF
    k = 0.80                                   # 余白を取って少し小さく
    ctx.translate(BOX * (1 - k) / 2, BOX * (1 - k) / 2 - 0.6)
    ctx.scale(k, k)
    ctx.translate(tx, ty)
    ctx.scale(sc, sc)
    draw_run(ctx, 5 / N_RUN, max(2.3, 1.7 * px / k) / sc, max(0.85, 0.62 * px / k) / sc)
    ctx.pop_group_to_source()
    ctx.paint()
    surf.flush()
    im = Image.frombuffer("RGBA", (size, size), bytes(surf.get_data()), "raw", "BGRa", 0, 1)
    return im.convert("RGBA")                  # 非プリマルチプライに戻る


def write_ico(path, images):
    """16〜64 は BMP 形式、256 は PNG 形式で格納する (互換性のため)。"""
    import io
    entries = []
    for im in images:
        size = im.width
        if size >= 256:
            buf = io.BytesIO()
            im.save(buf, "PNG")
            data = buf.getvalue()
        else:
            px = im.tobytes("raw", "BGRA")
            rows = [px[y * size * 4:(y + 1) * size * 4] for y in range(size)]
            xor = b"".join(reversed(rows))
            and_row = bytes(((size + 31) // 32) * 4)
            data = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, len(xor) + len(and_row) * size,
                               0, 0, 0, 0) + xor + and_row * size
        entries.append((size, data))
    head = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    body = b""
    for size, data in entries:
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        body += data
    path.write_bytes(head + body)


def preview(frames):
    show = [16, 20, 24, 32, 48]
    nf = N_RUN + N_SLEEP + N_WAKE
    pad, zoom = 6, 8
    row_h = max(show) + pad
    w = pad + sum((s + pad) * nf + 14 for s in show)
    themes = [((255, 255, 255), (32, 32, 32)), ((31, 31, 31), (243, 243, 243)), ((240, 160, 64), (32, 32, 32))]
    zh = 16 * zoom + pad
    sheet = Image.new("RGBA", (max(w, pad + (16 * zoom + pad) * nf), len(themes) * row_h + pad + 2 * zh + pad),
                      (120, 120, 120, 255))
    y = pad
    for fg, bg in themes:
        x = pad
        for s in show:
            for fi in range(nf):
                sheet.paste(tint(frames[s][fi], s, fg, bg), (x, y))
                x += s + pad
            x += 14
        y += row_h
    for fg, bg in themes[:2]:                  # 16px を 8 倍に拡大
        x = pad
        for fi in range(nf):
            sheet.paste(tint(frames[16][fi], 16, fg, bg).resize((16 * zoom, 16 * zoom), Image.NEAREST), (x, y))
            x += 16 * zoom + pad
        y += zh
    sheet.save(ROOT / "build" / "preview.png")

    big = Image.new("RGBA", (pad + (96 + pad) * nf, 96 + 2 * pad), (32, 32, 32, 255))
    for fi in range(nf):
        kind, kk = ("run", fi) if fi < N_RUN else ("sleep", fi - N_RUN) if fi < N_RUN + N_SLEEP \
            else ("wake", fi - N_RUN - N_SLEEP)
        m = render(kind, kk, 96)
        big.paste(tint(m, 96, (255, 255, 255), (32, 32, 32)), (pad + (96 + pad) * fi, pad))
    big.save(ROOT / "build" / "preview_big.png")


RUN_TF = run_transform()

if __name__ == "__main__":
    for d in ("src", "res", "build"):
        (ROOT / d).mkdir(exist_ok=True)
    frames = {}
    for size in SIZES:
        frames[size] = [render("run", k, size) for k in range(N_RUN)] + \
                       [render("sleep", k, size) for k in range(N_SLEEP)] + \
                       [render("wake", k, size) for k in range(N_WAKE)]
    write_header(frames)
    icons = [app_icon(s) for s in (16, 20, 24, 32, 40, 48, 64, 256)]
    write_ico(ROOT / "res" / "app.ico", icons)
    icons[-1].save(ROOT / "build" / "app_icon_256.png")
    strip = Image.new("RGBA", (16 + 24 + 32 + 48 + 64 + 6 * 8, 80), (243, 243, 243, 255))
    x = 8
    for im in icons:
        if im.width in (16, 24, 32, 48, 64):
            strip.alpha_composite(im, (x, 8))
            x += im.width + 8
    strip.save(ROOT / "build" / "app_icon_strip.png")
    preview(frames)
    print("ok", RUN_TF, "header bytes:", (ROOT / "src" / "frames.h").stat().st_size)
