#!/usr/bin/env python3
"""The README banner: the game's logo, "PS5" set to match it, and the build number in a bar beside the logo's own.

    py make_banner.py [--logo port/ps5/art/logo.webp] [--font BOLD_EXTENDED.otf] [--version 0.5] [--out docs/banner.png]

The logo is the owner's picture and is not in the repository. The version comes from PORT_VERSION in main_ps5.c.
The lettering wants a bold extended square face (Microgramma Bold Extended is what the logo is close to); without
--font the per-user Windows font folder is searched for one, and the hub's Oswald is the fallback.
"""
import argparse, glob, math, os, re, sys
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))

# The logo's own measures, in its pixels (2000 x 493): the big letters, the bar under them, and their slants.
LOGO_W, LOGO_H = 2000, 493
CAP_TOP, CAP_BOTTOM = 38, 356
BAR_TOP, BAR_BOTTOM = 394, 493
BAR_RIGHT_TOP = 1985
K_BAR = 0.4215          # the bar's ends lean this much (x per y)
K_TEXT = 0.28           # the letters lean this much

W, H = 2000, 560        # the banner
INK = (255, 255, 255, 255)
BLUE = (0, 112, 209, 255)
BG_TOP, BG_BOTTOM = (10, 13, 19), (4, 5, 8)


def find_font(arg):
    if arg:
        return arg
    local = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Fonts")
    for pat in ("*Microgramma*Ext*Bold*", "*Eurostile*Ext*Bold*", "*Eurostile*Bold*Ext*"):
        for d in (local, r"C:\Windows\Fonts", "/usr/share/fonts", os.path.expanduser("~/.fonts")):
            hit = sorted(glob.glob(os.path.join(d, "**", pat), recursive=True))
            if hit:
                return hit[0]
    return os.path.join(ROOT, "port", "ps5", "hub", "assets", "fonts", "oswald-latin-700-normal.ttf")


def version_from_source():
    src = open(os.path.join(ROOT, "port", "ps5", "main_ps5.c"), encoding="utf8", errors="replace").read()
    m = re.search(r'#define\s+PORT_VERSION\s+"([^"]+)"', src)
    return m.group(1) if m else "0.0"


def lettering(text, font_path, cap, tracking, squeeze, weight, lean):
    """White text on a clear layer: capital height `cap`, `tracking` px between letters, width times `squeeze`,
    strokes thickened by `weight` px, leaning by `lean`. Returns the layer cut to its ink."""
    probe = ImageFont.truetype(font_path, 400)
    l, t, r, b = probe.getbbox("H")
    font = ImageFont.truetype(font_path, max(8, round(400 * (cap - 2 * weight) / (b - t))))
    pad = 40 + weight
    widths = [font.getlength(c) for c in text]
    w = int(sum(widths) + tracking * (len(text) - 1)) + 2 * pad + 40
    asc, desc = font.getmetrics()
    layer = Image.new("L", (w, asc + desc + 2 * pad), 0)
    d = ImageDraw.Draw(layer)
    x = pad
    for c, cw in zip(text, widths):
        d.text((x, pad), c, font=font, fill=255)
        x += cw + tracking
    if weight:
        layer = layer.filter(ImageFilter.MaxFilter(2 * weight + 1)).filter(ImageFilter.GaussianBlur(0.6))
    if squeeze != 1.0:
        layer = layer.resize((max(1, round(layer.width * squeeze)), layer.height), Image.LANCZOS)
    box = layer.getbbox()
    layer = layer.crop(box)
    hh = layer.height
    out_w = layer.width + math.ceil(lean * hh) + 2
    layer = layer.transform((out_w, hh), Image.AFFINE, (1, lean, -lean * hh, 0, 1, 0), resample=Image.BICUBIC)
    return layer.crop(layer.getbbox())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--logo", default=os.path.join(ROOT, "port", "ps5", "art", "logo.webp"))
    ap.add_argument("--font", default=None)
    ap.add_argument("--version", default=None)
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "banner.png"))
    a = ap.parse_args()
    version = a.version or version_from_source()
    font = find_font(a.font)

    logo = Image.open(a.logo).convert("RGBA")
    if logo.size != (LOGO_W, LOGO_H):
        logo = logo.resize((LOGO_W, LOGO_H), Image.LANCZOS)

    # "PS5" at the big letters' height and lean, starting a gap to the right of the logo.
    cap = CAP_BOTTOM - CAP_TOP
    ps5 = lettering("PS5", font, cap, tracking=-6, squeeze=0.84, weight=7, lean=K_TEXT)
    gap = 120
    x_ps5 = LOGO_W + gap
    lock_w = x_ps5 + ps5.width + 12
    lock = Image.new("RGBA", (lock_w, LOGO_H), (0, 0, 0, 0))
    lock.alpha_composite(logo, (0, 0))
    # Stand it on the flat foot of the "P": the round letters reach a little past the line, as they should.
    foot = ps5.crop((0, 0, ps5.width // 4, ps5.height)).getbbox()[3]
    lock.paste(Image.new("RGBA", ps5.size, INK), (x_ps5, CAP_BOTTOM - foot), ps5)

    # The build number in a bar that carries on from the logo's bar, a slanted gap apart.
    bar_h = BAR_BOTTOM - BAR_TOP
    slit = 34
    xa = BAR_RIGHT_TOP + slit                       # top-left corner
    xb = x_ps5 + ps5.width                          # top-right corner, under the end of "PS5"
    dx = K_BAR * bar_h
    d = ImageDraw.Draw(lock)
    d.polygon([(xa, BAR_TOP), (xb, BAR_TOP), (xb - dx, BAR_BOTTOM), (xa - dx, BAR_BOTTOM)], fill=BLUE)
    label = lettering("BUILD " + version, font, 47, tracking=22, squeeze=0.92, weight=1, lean=K_TEXT)
    cx = (xa + xb - dx) / 2
    lock.paste(Image.new("RGBA", label.size, INK), (round(cx - label.width / 2), round(BAR_TOP + (bar_h - label.height) / 2)), label)

    # The backdrop: near black, two faint leaning bands and a little blue light behind "PS5".
    bg = Image.new("RGB", (W, H))
    px = ImageDraw.Draw(bg)
    for y in range(H):
        t = y / (H - 1)
        px.line([(0, y), (W, y)], fill=tuple(round(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * t) for i in range(3)))
    bands = Image.new("L", (W, H), 0)
    bd = ImageDraw.Draw(bands)
    for x0, wide, alpha in ((1180, 260, 10), (1520, 120, 7), (-140, 200, 6)):
        bd.polygon([(x0 + K_BAR * H, 0), (x0 + wide + K_BAR * H, 0), (x0 + wide, H), (x0, H)], fill=alpha)
    bg.paste(Image.new("RGB", (W, H), (255, 255, 255)), (0, 0), bands)
    glow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(glow).ellipse([W * 0.56, H * 0.05, W * 1.02, H * 1.05], fill=46)
    glow = glow.filter(ImageFilter.GaussianBlur(150))
    bg.paste(Image.new("RGB", (W, H), BLUE[:3]), (0, 0), glow)

    # The lockup, scaled to leave an even margin, in the middle.
    margin = 120
    s = min((W - 2 * margin) / lock.width, (H - 2 * 120) / lock.height)
    small = lock.resize((round(lock.width * s), round(lock.height * s)), Image.LANCZOS)
    out = bg.convert("RGBA")
    out.alpha_composite(small, ((W - small.width) // 2, (H - small.height) // 2))

    # Rounded corners, so it sits well on GitHub's light and dark pages.
    mask = Image.new("L", (W * 2, H * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W * 2 - 1, H * 2 - 1], radius=56, fill=255)
    out.putalpha(mask.resize((W, H), Image.LANCZOS))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    out.save(a.out, optimize=True)
    print(a.out, out.size, os.path.getsize(a.out), "bytes; build", version, "; lettering:", os.path.basename(font))


if __name__ == "__main__":
    sys.exit(main())
