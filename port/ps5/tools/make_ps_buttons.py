#!/usr/bin/env python3
"""Draw the "playstation" texture pack: the game's two button sheets with the DualSense's buttons.

    python make_ps_buttons.py OUT_DIR [FONT.ttf]

The game draws its button prompts from two small sheets of 32x32 pictures: glossy plastic A, B, X and Y, the
triggers as keys, Start and Back, the sticks. This draws the same sheets four times as sharp in that glossy
plastic look, in black with white PlayStation symbols, each picture where the game's one sits, from the numbers
in ps_buttons.json (which sheet, which cell, centre and size). No game pixels are read or copied. The output is
OUT_DIR/manifest.ini and OUT_DIR/textures/<sheet id>.png, which the runtime's texture packs swap in.

By position on the pad: A -> Cross, B -> Circle, X -> Square, Y -> Triangle, triggers -> L2 and R2, white -> R1,
black -> L1, Start -> Options, Back -> the touch pad, stick clicks -> L3 and R3.
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SCALE = 4      # output size against the original
SS = 4         # supersampling while drawing
K = SCALE * SS
CELL = 32
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "..", "hub", "assets", "fonts", "oswald-latin-700-normal.ttf")
WHITE = (244, 245, 247)


def font(px):
    return ImageFont.truetype(FONT, max(4, int(px)))


def grid(n):
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) + 0.5
    return x, y


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def layer(n, rgb, alpha):
    """An RGBA picture from a colour field (n x n x 3, 0..255) and a coverage field (0..1)."""
    a = np.clip(alpha, 0, 1)
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), a * 255]).astype(np.uint8), "RGBA")


def plastic(n, shape, cx, cy, r, tint=(1.0, 1.0, 1.0)):
    """Glossy black plastic over `shape` (coverage 0..1), lit from the upper left as the game's own buttons are:
    a dome that is lighter where the light falls, a crescent of reflected light inside the upper left edge with a
    bright point in it, a faint bounce of light inside the lower right edge, and a rim that turns away to black."""
    x, y = grid(n)
    dx, dy = (x - cx) / r, (y - cy) / r
    d = np.sqrt(dx * dx + dy * dy)
    lit = smooth(1.0 - np.sqrt((dx + 0.34) ** 2 + (dy + 0.40) ** 2) / 1.25)
    body = 7 + 40 * lit ** 1.5                                          # the dome
    body *= 1.0 - 0.45 * smooth((d - 0.80) / 0.22)                      # the rim turns away
    ang = np.arctan2(dy, dx)                                            # -135 degrees is the upper left
    def arc(centre, width):
        t = np.abs(np.angle(np.exp(1j * (ang - centre)))) / width
        return smooth(1.0 - t)
    band = smooth((d - 0.60) / 0.16) * smooth((0.93 - d) / 0.10)
    body += 96 * band * arc(-2.25, 1.0) ** 1.4                          # the crescent, upper left, by the edge
    hx, hy = dx + 0.47, dy + 0.54
    body += 150 * np.exp(-(hx * hx + hy * hy) / 0.012)                  # its bright point
    body += 34 * smooth((d - 0.62) / 0.18) * smooth((0.94 - d) / 0.09) * arc(0.85, 0.85) ** 1.6   # the bounce
    # a thin grey edge all the way round, so black plastic still has an outline on a dark menu
    cover = np.clip(shape, 0, 1)
    inner = np.asarray(Image.fromarray((cover * 255).astype(np.uint8), "L").filter(ImageFilter.MinFilter(int(r * 0.07) * 2 + 1))
                       .filter(ImageFilter.GaussianBlur(r * 0.02)), np.float32) / 255
    body += 62 * np.clip(cover - inner, 0, 1)
    rgb = np.dstack([body * tint[0], body * tint[1], body * tint[2] * 1.05])
    return layer(n, rgb, shape)


def disc(n, cx, cy, r, soft=1.2):
    x, y = grid(n)
    return np.clip((r - np.sqrt((x - cx) ** 2 + (y - cy) ** 2)) / soft + 0.5, 0, 1)


def rounded(n, box, radius, soft=1.2):
    x, y = grid(n)
    x0, y0, x1, y1 = box
    qx = np.abs(x - (x0 + x1) / 2) - (x1 - x0) / 2 + radius
    qy = np.abs(y - (y0 + y1) / 2) - (y1 - y0) / 2 + radius
    dist = np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qy, 0) ** 2) + np.minimum(np.maximum(qx, qy), 0) - radius
    return np.clip(-dist / soft + 0.5, 0, 1)


def ink(n, draw_fn, color=WHITE, shadow=0.55, drop=None):
    """White ink with a soft dark edge under it, so it reads as printed on the plastic."""
    mask = Image.new("L", (n, n), 0)
    draw_fn(ImageDraw.Draw(mask))
    out = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    if shadow:
        blur = mask.filter(ImageFilter.GaussianBlur(n / 60))
        sh = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        sh.putalpha(blur.point(lambda v: int(min(255, v * 1.6) * shadow)))
        off = int(drop if drop is not None else n / 110)
        out.alpha_composite(sh, (off, off))
    # the ink itself, a touch darker towards the bottom
    grad = np.linspace(1.0, 0.86, n, dtype=np.float32)[:, None]
    col = np.dstack([np.full((n, n), c, np.float32) * grad for c in color])
    top = layer(n, col, np.asarray(mask, np.float32) / 255)
    out.alpha_composite(top)
    return out


def outline(n, shape, width, strength=0.85):
    """A dark edge around a shape, as the game's pictures have against any background."""
    m = Image.fromarray((np.clip(shape, 0, 1) * 255).astype(np.uint8), "L")
    grown = m.filter(ImageFilter.MaxFilter(int(width) * 2 + 1)).filter(ImageFilter.GaussianBlur(width / 3))
    out = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    out.putalpha(grown.point(lambda v: int(v * strength)))
    return out


def text_fn(text, cx, cy, height, n, squeeze=1.0):
    f = font(height * 1.42)
    def draw(d):
        box = d.textbbox((0, 0), text, font=f)
        w, h = box[2] - box[0], box[3] - box[1]
        if squeeze != 1.0:
            tmp = Image.new("L", (int(w) + 8, int(h) + 8), 0)
            ImageDraw.Draw(tmp).text((4 - box[0], 4 - box[1]), text, font=f, fill=255)
            tmp = tmp.resize((max(1, int(tmp.width * squeeze)), tmp.height), Image.LANCZOS)
            d._image.paste(255, (int(cx - tmp.width / 2), int(cy - tmp.height / 2)), tmp)
        else:
            d.text((cx - w / 2 - box[0], cy - h / 2 - box[1]), text, font=f, fill=255)
    return draw


def face(n, cell):
    cx, cy, r = cell["c"][0] * K, cell["c"][1] * K, cell["r"] * K
    img = outline(n, disc(n, cx, cy, r), K * 0.5)
    img.alpha_composite(plastic(n, disc(n, cx, cy, r), cx, cy, r))
    w = r * 0.25
    def symbol(d):
        s = cell["symbol"]
        if s == "cross":
            a = r * 0.45
            d.line([(cx - a, cy - a), (cx + a, cy + a)], fill=255, width=int(w))
            d.line([(cx - a, cy + a), (cx + a, cy - a)], fill=255, width=int(w))
        elif s == "circle":
            a = r * 0.58
            d.ellipse([cx - a, cy - a, cx + a, cy + a], outline=255, width=int(w))
        elif s == "square":
            a = r * 0.50
            d.rounded_rectangle([cx - a, cy - a, cx + a, cy + a], radius=w * 0.3, outline=255, width=int(w))
        else:
            a = r * 0.64
            pts = [(cx + a * math.sin(t), cy + r * 0.10 - a * math.cos(t)) for t in (0, 2 * math.pi / 3, 4 * math.pi / 3)]
            d.line(pts + [pts[0], pts[1]], fill=255, width=int(w), joint="curve")
    img.alpha_composite(ink(n, symbol))
    return img


def key(n, cell):
    x0, y0, x1, y1 = [v * K for v in cell["box"]]
    rad = min(x1 - x0, y1 - y0) * 0.2
    shape = rounded(n, (x0, y0, x1, y1), rad)
    img = outline(n, shape, K * 0.45)
    cx, cy, r = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0) * 0.62
    img.alpha_composite(plastic(n, shape, cx, cy, r))
    # the bevel a key has: a light upper edge and a dark lower one
    x, y = grid(n)
    inner = rounded(n, (x0 + K * 0.9, y0 + K * 0.9, x1 - K * 0.9, y1 - K * 0.9), rad * 0.7)
    edge = np.clip(shape - inner, 0, 1)
    light = edge * smooth(((y0 + y1) / 2 - y + (x0 + x1) / 2 - x) / (y1 - y0) + 0.5)
    img.alpha_composite(layer(n, np.full((n, n, 3), 255.0), light * 0.30))
    img.alpha_composite(layer(n, np.zeros((n, n, 3)), (edge - light) * 0.45))
    h = (y1 - y0) * (0.50 if len(cell["text"]) > 1 else 0.58)
    img.alpha_composite(ink(n, text_fn(cell["text"], cx, cy + K * 0.1, h, n)))
    return img


def stick(n, cell):
    cx, cy, r = cell["c"][0] * K, cell["c"][1] * K, cell["r"] * K
    img = outline(n, disc(n, cx, cy, r), K * 0.45)
    img.alpha_composite(plastic(n, disc(n, cx, cy, r), cx, cy, r))
    # a stick's top: a raised ring around a shallow dish
    ring = np.clip(disc(n, cx, cy, r * 0.86) - disc(n, cx, cy, r * 0.74), 0, 1)
    img.alpha_composite(layer(n, np.full((n, n, 3), 150.0), ring * 0.55))
    t = cell["text"]
    img.alpha_composite(ink(n, text_fn(t, cx, cy + K * 0.1, r * (0.74 if len(t) > 1 else 0.98), n)))
    return img


def options(n, cell):
    # the word where the game has START, over the small button
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    word = ink(n, text_fn("OPTIONS", n / 2, 10.3 * K, 6.6 * K, n, squeeze=0.80), shadow=0.95, drop=K * 0.35)
    edge = outline(n, np.asarray(word.getchannel("A"), np.float32) / 255, K * 0.35, 0.9)
    img.alpha_composite(edge)
    img.alpha_composite(word)
    box = (11.0 * K, 20.5 * K, 21.0 * K, 30.0 * K)          # the DualSense's Options button: a small upright pill
    shape = rounded(n, box, 4.6 * K)
    img.alpha_composite(outline(n, shape, K * 0.4))
    img.alpha_composite(plastic(n, shape, 16 * K, 25.2 * K, 6.5 * K))
    def lines(d):
        for k in (-1, 0, 1):
            d.line([(13.6 * K, (25.3 + k * 1.7) * K), (18.4 * K, (25.3 + k * 1.7) * K)], fill=255, width=int(K * 0.75))
    img.alpha_composite(ink(n, lines, shadow=0.4))
    return img


def touchpad(n, cell):
    box = (3.0 * K, 9.5 * K, 29.0 * K, 26.5 * K)
    shape = rounded(n, box, 4.2 * K)
    img = outline(n, shape, K * 0.45)
    img.alpha_composite(plastic(n, shape, 16 * K, 18 * K, 15 * K))
    def mark(d):
        d.rounded_rectangle([6.0 * K, 12.2 * K, 26.0 * K, 23.8 * K], radius=2.6 * K, outline=255, width=int(K * 0.9))
        d.ellipse([14.3 * K, 16.3 * K, 17.7 * K, 19.7 * K], fill=255)
    img.alpha_composite(ink(n, mark, shadow=0.4))
    return img


def dpad(n, cell):
    cx, cy, r = cell["c"][0] * K, cell["c"][1] * K, cell["r"] * K
    img = layer(n, np.full((n, n, 3), 26.0), disc(n, cx, cy, r) * 0.55)
    arm, reach = r * 0.30, r * 0.80
    shape = np.maximum(rounded(n, (cx - arm, cy - reach, cx + arm, cy + reach), arm * 0.35),
                       rounded(n, (cx - reach, cy - arm, cx + reach, cy + arm), arm * 0.35))
    img.alpha_composite(outline(n, shape, K * 0.4, 0.7))
    img.alpha_composite(plastic(n, shape, cx, cy, r))
    return img


def warning(n, cell):
    cx, cy, r = cell["c"][0] * K, cell["c"][1] * K, cell["r"] * K
    def diamond(scale):
        def f(d):
            a = r * scale
            d.polygon([(cx, cy - a), (cx + a, cy), (cx, cy + a), (cx - a, cy)], fill=255)
        return f
    img = ink(n, diamond(1.0), color=(18, 18, 14), shadow=0.5)
    img.alpha_composite(ink(n, diamond(0.80), color=(214, 208, 34), shadow=0))
    def bang(d):
        d.rounded_rectangle([cx - r * 0.09, cy - r * 0.46, cx + r * 0.09, cy + r * 0.12], radius=r * 0.05, fill=255)
        d.ellipse([cx - r * 0.10, cy + r * 0.24, cx + r * 0.10, cy + r * 0.44], fill=255)
    img.alpha_composite(ink(n, bang, color=(18, 18, 14), shadow=0))
    return img


def chevron(n, cell):
    x0, y0, x1, y1 = [v * K for v in cell["box"]]
    s = cell["dir"]
    tip, back = (x1, x0) if s > 0 else (x0, x1)
    mid = (y0 + y1) / 2
    thick = (x1 - x0) * 0.46
    pts = [(back, y0), (back + s * thick, y0), (tip, mid), (back + s * thick, y1), (back, y1), (tip - s * thick, mid)]
    img = ink(n, lambda d: d.polygon(pts, fill=255), color=(20, 20, 12), shadow=0.5)
    inner = [(px + (K * 0.9 if px < (x0 + x1) / 2 else -K * 0.9) * 0.6, py + (K * 0.8 if py < mid else -K * 0.8 if py > mid else 0))
             for px, py in pts]
    img.alpha_composite(ink(n, lambda d: d.polygon(inner, fill=255), color=(226, 222, 40), shadow=0))
    return img


KINDS = {"face": face, "key": key, "stick": stick, "options": options, "touchpad": touchpad, "dpad": dpad,
         "warning": warning, "chevron": chevron}


def main():
    out = sys.argv[1]
    spec = json.load(open(os.path.join(HERE, "ps_buttons.json")))
    os.makedirs(os.path.join(out, "textures"), exist_ok=True)
    lines = ["[pack]", "schema=1", "name=PlayStation buttons", "", "[textures]"]
    n = CELL * K
    for sheet in spec["sheets"]:
        big = Image.new("RGBA", (sheet["w"] * K, sheet["h"] * K), (0, 0, 0, 0))
        for cell in sheet["cells"]:
            big.alpha_composite(KINDS[cell["kind"]](n, cell), (cell["at"][0] * n, cell["at"][1] * n))
        # down to the pack's size with the colour kept clean at the edges (premultiplied)
        a = np.asarray(big, np.float32) / 255
        pm = np.dstack([a[..., :3] * a[..., 3:], a[..., 3:]])
        size = (sheet["w"] * SCALE, sheet["h"] * SCALE)
        small = np.dstack([np.asarray(Image.fromarray(pm[..., i]).resize(size, Image.LANCZOS)) for i in range(4)])
        al = np.clip(small[..., 3:], 0, 1)
        rgb = np.where(al > 1e-3, small[..., :3] / np.maximum(al, 1e-3), 0)
        img = Image.fromarray((np.dstack([np.clip(rgb, 0, 1), al]) * 255).round().astype(np.uint8), "RGBA")
        img.save(os.path.join(out, "textures", sheet["id"] + ".png"))
        lines.append("%s=textures/%s.png" % (sheet["id"], sheet["id"]))
        print(sheet["name"], img.size)
    open(os.path.join(out, "manifest.ini"), "w", newline="\n").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
