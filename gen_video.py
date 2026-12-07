#!/usr/bin/env python3
"""ASTRAL AGE — One Minute of Star Magic.
Procedural pilot for an 80s New Age space-magic fantasy series.
Renders 8 distinct shots (1080x1920), assembles them into a ~56s vertical
MP4 with slow zooms + crossfades, synthesises an original synth-pad score,
and writes keyframes.jpg (the 8-still sheet) with the exact ffmpeg commands
from the bounty brief. Everything is generated here: no borrowed art, music,
clips or characters. Run: python3 gen_video.py  -> prints video path.
"""
import math, os, random, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops

W, H = 1080, 1920
HERE = os.path.dirname(os.path.abspath(__file__))
FRAMES = os.path.join(HERE, "frames")
os.makedirs(FRAMES, exist_ok=True)
rng = random.Random(1987)

# ---------- colour helpers ----------
def C(hexs):
    hexs = hexs.lstrip('#')
    return tuple(int(hexs[i:i+2], 16) for i in (0, 2, 4))

def vgrad(stops, w=W, h=H):
    """stops: [(pos0-1, (r,g,b)), ...] -> RGB array (h,w,3) uint8."""
    y = np.linspace(0, 1, h)
    arr = np.zeros((h, w, 3), dtype=np.float64)
    for ch in range(3):
        xs = [p for p, _ in stops]
        ys = [c[ch] for _, c in stops]
        arr[:, :, ch] = np.interp(y, xs, ys)[:, None]
    return np.clip(arr, 0, 255).astype(np.uint8)

def nebula(base, blobs, strength=0.55, seed=1):
    """Add soft coloured nebula clouds. blobs: [(x01,y01,r01,(r,g,b)),...]."""
    r = random.Random(seed)
    small = Image.new("RGB", (135, 240), (0, 0, 0))
    d = ImageDraw.Draw(small)
    for (x, y, rad, col) in blobs:
        for k in range(5, 0, -1):
            rr = rad * k / 5.0
            a = 0.16 * (6 - k) / 5.0
            d.ellipse([135*x - 135*rr, 240*y - 240*rr*0.6,
                       135*x + 135*rr, 240*y + 240*rr*0.6],
                      fill=tuple(int(v * a) for v in col))
    small = small.resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(18))
    arr = np.asarray(base).astype(np.float64)
    nb = np.asarray(small).astype(np.float64)
    out = np.clip(arr + nb * strength, 0, 255).astype(np.uint8)
    return Image.fromarray(out)

def stars(img, n=420, seed=2, ymax=0.95):
    r = random.Random(seed)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for _ in range(n):
        x = r.uniform(0, W); y = r.uniform(0, H * ymax)
        b = r.uniform(0.35, 1.0); s = r.uniform(0.6, 2.2)
        col = (255, 255, 255, int(255 * b)) if r.random() < 0.7 else \
              (180, 220, 255, int(255 * b)) if r.random() < 0.5 else \
              (255, 210, 235, int(255 * b))
        d.ellipse([x - s, y - s, x + s, y + s], fill=col)
        if r.random() < 0.06:  # sparkle cross
            L = s * 7
            d.line([x - L, y, x + L, y], fill=col, width=1)
            d.line([x, y - L, x, y + L], fill=col, width=1)
    glow = ov.filter(ImageFilter.GaussianBlur(1.2))
    img = Image.alpha_composite(img.convert("RGBA"), glow)
    return img.convert("RGB")

def glow_draw(img, fn, blur=14, gain=1.0):
    """Draw bright shapes on a layer, blur, screen-add onto img."""
    layer = Image.new("RGB", (W, H), (0, 0, 0))
    fn(ImageDraw.Draw(layer))
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(img).astype(np.float64)
    b = np.asarray(layer).astype(np.float64) * gain
    out = np.clip(255 - (255 - a) * (255 - np.clip(b, 0, 255)) / 255.0, 0, 255)
    return Image.fromarray(out.astype(np.uint8))

def chrome_sun(img, cx, cy, r, top="#ffe95e", mid="#ff9a3d", bot="#ff2e88"):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    grad = np.zeros((2 * r + 1, 2 * r + 1, 3), dtype=np.uint8)
    ct, cm, cb = C(top), C(mid), C(bot)
    for yy in range(2 * r + 1):
        t = yy / (2 * r)
        if t < 0.5:
            col = tuple(int(ct[i] + (cm[i] - ct[i]) * t * 2) for i in range(3))
        else:
            col = tuple(int(cm[i] + (cb[i] - cm[i]) * (t - 0.5) * 2) for i in range(3))
        grad[yy, :, :] = col
    sun = Image.fromarray(grad, "RGB").convert("RGBA")
    # horizontal slits, thicker toward the bottom
    sd = ImageDraw.Draw(sun)
    y = r * 0.55
    gap = 3
    while y < 2 * r:
        sd.rectangle([0, y, 2 * r, y + gap], fill=(0, 0, 0, 255))
        y += gap + max(6, int((y / (2 * r)) * 46))
        gap += 2
    sun.putalpha(mask.crop((cx - r, cy - r, cx + r + 1, cy + r + 1)))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([cx - r - 26, cy - r - 26, cx + r + 26, cy + r + 26],
               outline=(255, 120, 180, 90), width=26)
    img = Image.alpha_composite(img.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(10)))
    img.paste(sun, (cx - r, cy - r), sun)
    return img.convert("RGB")

def sigil(img, cx, cy, r, col="#7df9ff", lw=5, runes=12, seed=3):
    """Glowing magic circle: rings, radial ticks, rune diamonds."""
    rr = random.Random(seed)
    def draw(d):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=C(col), width=lw)
        d.ellipse([cx - r * 0.78, cy - r * 0.78, cx + r * 0.78, cy + r * 0.78],
                  outline=C(col), width=max(2, lw - 2))
        d.ellipse([cx - r * 0.45, cy - r * 0.45, cx + r * 0.45, cy + r * 0.45],
                  outline=C(col), width=max(2, lw - 2))
        for k in range(runes):
            a = 2 * math.pi * k / runes + 0.3
            x0 = cx + r * 0.82 * math.cos(a); y0 = cy + r * 0.82 * math.sin(a)
            x1 = cx + r * 0.96 * math.cos(a); y1 = cy + r * 0.96 * math.sin(a)
            d.line([x0, y0, x1, y1], fill=C(col), width=lw)
            mx = cx + r * 0.60 * math.cos(a + 0.26); my = cy + r * 0.60 * math.sin(a + 0.26)
            s = r * 0.07
            d.polygon([(mx, my - s), (mx + s, my), (mx, my + s), (mx - s, my)],
                      outline=C(col), width=2)
        for k in range(4):
            a = math.pi / 2 * k + 0.78
            x0 = cx + r * 0.45 * math.cos(a); y0 = cy + r * 0.45 * math.sin(a)
            d.ellipse([x0 - 9, y0 - 9, x0 + 9, y0 + 9], fill=C("#ffd76a"))
    img = glow_draw(img, draw, blur=10, gain=1.15)
    return img

def crystal(img, x, y_base, w, hgt, col1, col2, tilt=0.0):
    """Faceted crystal rising from y_base."""
    d = ImageDraw.Draw(img, "RGBA")
    tipx = x + tilt * w
    pts = [(tipx, y_base - hgt), (x + w / 2, y_base - hgt * 0.35),
           (x + w * 0.42, y_base), (x - w * 0.42, y_base),
           (x - w / 2, y_base - hgt * 0.35)]
    d.polygon(pts, fill=col1 + (235,))
    d.polygon([(tipx, y_base - hgt), (x + w / 2, y_base - hgt * 0.35),
               (x + w * 0.18, y_base - hgt * 0.1), (x + w * 0.05, y_base - hgt * 0.3)],
              fill=col2 + (255,))
    d.line([(tipx, y_base - hgt), (x + w * 0.05, y_base - hgt * 0.3)], fill=(255, 255, 255, 220), width=3)
    d.line([(tipx, y_base - hgt), (x + w / 2, y_base - hgt * 0.35)], fill=(255, 255, 255, 160), width=2)
    return img

def traveller(img, x, y_base, s=1.0, staff=True, flip=False, rim="#7df9ff"):
    """The hooded traveller: dark indigo cloak, glowing rim, gold staff orb.
    Same figure in every shot so the viewer remembers them."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    def X(v): return x + (-v if flip else v) * s
    def Y(v): return y_base + v * s
    cloak = [(X(-14), Y(-302)), (X(24), Y(-264)), (X(40), Y(-222)),
             (X(52), Y(-122)), (X(80), Y(-4)), (X(34), Y(2)),
             (X(0), Y(-6)), (X(-32), Y(2)), (X(-68), Y(-10)),
             (X(-50), Y(-132)), (X(-38), Y(-216)), (X(-22), Y(-264))]
    d.polygon(cloak, fill=(16, 12, 46, 255))
    d.polygon(cloak, outline=C(rim) + (255,), width=max(2, int(3 * s)))
    # hood shadow + glowing eyes
    d.ellipse([min(X(-13), X(13)), Y(-272), max(X(-13), X(13)), Y(-238)], fill=(4, 3, 14, 255))
    d.ellipse([min(X(-6), X(-2)), Y(-262), max(X(-6), X(-2)), Y(-258)], fill=(140, 240, 255, 255))
    d.ellipse([min(X(2), X(6)), Y(-262), max(X(2), X(6)), Y(-258)], fill=(140, 240, 255, 255))
    # cloak fold lines
    d.line([X(-8), Y(-210), X(-16), Y(-30)], fill=(90, 70, 160, 200), width=2)
    d.line([X(14), Y(-205), X(26), Y(-24)], fill=(90, 70, 160, 200), width=2)
    if staff:
        sx = X(58)
        d.line([sx, Y(-30), sx + 6 * s, Y(-332)], fill=(150, 110, 60, 255), width=max(3, int(5 * s)))
        ox, oy = sx + 6 * s, Y(-342)
        d.ellipse([ox - 15 * s, oy - 15 * s, ox + 15 * s, oy + 15 * s],
                  fill=(255, 214, 106, 255), outline=(255, 240, 190, 255), width=2)
    gl = layer.filter(ImageFilter.GaussianBlur(3))
    img = Image.alpha_composite(img.convert("RGBA"), gl)
    img = Image.alpha_composite(img, layer)
    return img.convert("RGB")

def ground(img, y0, col_top, col_bot, reflect=None):
    """Dark foreground floor with a soft reflection glow streak."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for yy in range(y0, H):
        t = (yy - y0) / (H - y0)
        c = tuple(int(col_top[i] + (col_bot[i] - col_top[i]) * t) for i in range(3))
        d.line([0, yy, W, yy], fill=c + (255,))
    img = Image.alpha_composite(img.convert("RGBA"), ov)
    if reflect:
        cx, cy, r, col = reflect
        img = glow_draw(img.convert("RGB"),
                         lambda dd: dd.ellipse([cx - r, cy - r * 0.14, cx + r, cy + r * 0.14],
                                               fill=C(col)), blur=26, gain=0.8)
    return img

def vignette(img, strength=0.32):
    ov = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(ov)
    d.ellipse([-W * 0.25, -H * 0.18, W * 1.25, H * 1.18], fill=255)
    ov = ov.filter(ImageFilter.GaussianBlur(180))
    black = Image.new("RGB", (W, H), (0, 0, 0))
    arr = np.asarray(img).astype(np.float64)
    m = (np.asarray(ov).astype(np.float64) / 255.0)[:, :, None]
    out = arr * (1 - strength + strength * m)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))

# ---------- the 8 shots ----------
def scene1():  # OPENING HOOK: sigil + chrome sun + traveller, centre stage
    img = Image.fromarray(vgrad([(0.0, C("#0b0626")), (0.45, C("#3b1160")),
                                 (0.72, C("#8a2a6d")), (1.0, C("#160a33"))]))
    img = nebula(img, [(0.2, 0.25, 0.55, (190, 60, 160)), (0.8, 0.18, 0.5, (60, 120, 220)),
                        (0.55, 0.42, 0.6, (230, 90, 140))], seed=11)
    img = stars(img, 520, seed=11)
    img = chrome_sun(img, 540, 1180, 300)
    img = sigil(img, 540, 620, 300, col="#ffd76a", runes=16, seed=11)
    img = glow_draw(img, lambda d: d.ellipse([500, 580, 580, 660], fill=C("#fff3c4")), blur=22, gain=1.2)
    img = ground(img, 1420, C("#1c0f3d"), C("#05030f"), reflect=(540, 1520, 260, "#ff5e9e"))
    img = traveller(img, 540, 1560, s=1.25, staff=True)
    return vignette(img)

def scene2():  # crystal forest causeway
    img = Image.fromarray(vgrad([(0.0, C("#04122e")), (0.5, C("#0e3a5c")),
                                 (0.75, C("#7a2d7e")), (1.0, C("#0a0618"))]))
    img = nebula(img, [(0.15, 0.3, 0.5, (40, 140, 190)), (0.85, 0.22, 0.45, (200, 70, 170))], seed=22)
    img = stars(img, 460, seed=22)
    img = chrome_sun(img, 830, 430, 150)
    img = sigil(img, 210, 380, 130, col="#7df9ff", runes=10, seed=22)
    for (x, yb, w, h, c1, c2, t) in [
            (120, 1500, 150, 620, C("#1fd6c9"), C("#b8fff4"), -0.12),
            (300, 1520, 110, 430, C("#c65df0"), C("#f3c8ff"), 0.1),
            (760, 1500, 170, 700, C("#1fd6c9"), C("#b8fff4"), 0.08),
            (940, 1520, 120, 480, C("#ff5e9e"), C("#ffc2dd"), -0.1),
            (60, 1560, 90, 320, C("#7a5cff"), C("#cfc2ff"), 0.15)]:
        img = crystal(img, x, yb, w, h, c1, c2, t)
    img = glow_draw(img, lambda d: [d.ellipse([x - 30, yb - 26, x + 30, yb + 26], fill=C("#7df9ff"))
                                    for (x, yb, w, h, c1, c2, t) in
                                    [(120, 1500, 0, 0, 0, 0, 0), (760, 1500, 0, 0, 0, 0, 0)]],
                    blur=20, gain=0.7)
    # causeway: converging light path
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(470, 1560), (610, 1560), (760, 1920), (320, 1920)], fill=(120, 90, 200, 90))
    for k in range(6):
        yy = 1560 + k * 60
        ww = 26 + k * 9
        d.line([540 - ww, yy, 540 + ww, yy], fill=(190, 240, 255, 160), width=3)
    img = ground(img, 1560, C("#120a2e"), C("#030208"))
    img = traveller(img, 540, 1700, s=1.15, staff=True, flip=False)
    return vignette(img)

def scene3():  # close-up: the crystal + orbiting sigils, traveller reaching
    img = Image.fromarray(vgrad([(0.0, C("#12042e")), (0.5, C("#4a1560")),
                                 (1.0, C("#0a0518"))]))
    img = nebula(img, [(0.7, 0.3, 0.6, (200, 60, 180)), (0.2, 0.65, 0.5, (70, 110, 230))], seed=33)
    img = stars(img, 380, seed=33)
    img = sigil(img, 540, 700, 330, col="#ff8ad8", runes=14, seed=33)
    img = sigil(img, 250, 1150, 120, col="#7df9ff", runes=8, seed=34)
    img = sigil(img, 830, 1200, 120, col="#ffd76a", runes=8, seed=35)
    img = crystal(img, 540, 1560, 420, 900, C("#ff5e9e"), C("#ffe3f1"), 0.0)
    img = glow_draw(img, lambda d: d.ellipse([470, 560, 610, 700], fill=C("#ffffff")), blur=30, gain=1.1)
    img = ground(img, 1560, C("#160a33"), C("#04020a"))
    img = traveller(img, 300, 1620, s=1.15, staff=False, flip=True)
    return vignette(img)

def scene4():  # floating chrome pyramid temple
    img = Image.fromarray(vgrad([(0.0, C("#020617")), (0.55, C("#1b2a6b")),
                                 (0.8, C("#a83a7a")), (1.0, C("#0a0618"))]))
    img = nebula(img, [(0.3, 0.35, 0.55, (90, 60, 200)), (0.8, 0.6, 0.5, (230, 80, 130))], seed=44)
    img = stars(img, 560, seed=44)
    img = chrome_sun(img, 540, 350, 120)
    # chrome pyramid: two facets + bright edges
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(540, 620), (830, 1180), (540, 1180)], fill=(216, 222, 240, 255))
    d.polygon([(540, 620), (250, 1180), (540, 1180)], fill=(120, 128, 170, 255))
    d.polygon([(540, 620), (830, 1180), (540, 1180)], outline=(255, 255, 255, 255), width=4)
    d.polygon([(540, 620), (250, 1180), (540, 1180)], outline=(200, 220, 255, 255), width=4)
    d.polygon([(540, 760), (700, 1080), (540, 1080)], fill=(255, 170, 220, 160))
    img = sigil(img, 540, 1180, 190, col="#7df9ff", runes=12, seed=44)
    # floating rocks
    for (x, y, w) in [(180, 1420, 150), (880, 1480, 120), (700, 1620, 90)]:
        d = ImageDraw.Draw(img, "RGBA")
        d.polygon([(x - w, y), (x + w, y), (x + w * 0.6, y + 60), (x - w * 0.5, y + 55)],
                  fill=(70, 66, 120, 255), outline=(150, 220, 255, 200), width=2)
    img = ground(img, 1620, C("#0d0a26"), C("#030208"))
    img = traveller(img, 180, 1420, s=0.75, staff=True)
    return vignette(img)

def scene5():  # sailing the nebula sea on a chrome crescent
    img = Image.fromarray(vgrad([(0.0, C("#0a0630")), (0.5, C("#5c1a72")),
                                 (0.78, C("#c94b7c")), (1.0, C("#0a0618"))]))
    img = nebula(img, [(0.25, 0.3, 0.6, (220, 70, 150)), (0.75, 0.2, 0.5, (60, 140, 230)),
                        (0.5, 0.55, 0.65, (160, 60, 200))], seed=55)
    img = stars(img, 500, seed=55)
    img = sigil(img, 830, 420, 150, col="#ffd76a", runes=10, seed=55)
    # chrome crescent sail
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.pieslice([170, 920, 910, 1660], 195, 345, fill=(238, 242, 255, 255))
    ld.pieslice([330, 1000, 890, 1620], 205, 335, fill=(10, 6, 48, 255))
    ld.arc([170, 920, 910, 1660], 195, 345, fill=(255, 255, 255, 255), width=6)
    img = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
    img = glow_draw(img, lambda d: d.arc([170, 920, 910, 1660], 195, 345, fill=C("#bfefff"), width=12),
                    blur=12, gain=1.0)
    # nebula sea: wavy glow bands
    for k, (yy, col) in enumerate([(1620, "#ff5e9e"), (1740, "#7df9ff"), (1850, "#c65df0")]):
        img = glow_draw(img, lambda d, yy=yy: d.ellipse([-120, yy - 26, W + 120, yy + 26], fill=C(col)),
                        blur=22, gain=0.55)
    img = traveller(img, 540, 1200, s=1.2, staff=True, flip=True)
    return vignette(img)

def scene6():  # ringed planet + mandala sky
    img = Image.fromarray(vgrad([(0.0, C("#03081f")), (0.5, C("#123a6e")),
                                 (0.8, C("#7a2d7e")), (1.0, C("#0a0618"))]))
    img = nebula(img, [(0.2, 0.25, 0.55, (60, 120, 230)), (0.75, 0.45, 0.5, (210, 70, 160))], seed=66)
    img = stars(img, 540, seed=66)
    # ringed planet
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.ellipse([330, 330, 750, 750], fill=(214, 138, 90, 255))
    ld.ellipse([330, 330, 750, 750], outline=(255, 220, 170, 255), width=3)
    for k, cc in enumerate([(255, 200, 120), (200, 120, 90), (255, 230, 180)]):
        ld.arc([330, 330 + 26 + k * 16, 750, 750 - 26 - k * 16], 200, 340, fill=cc + (220,), width=7)
    ld.ellipse([150, 500, 930, 640], outline=(255, 214, 150, 230), width=10)
    ld.ellipse([120, 480, 960, 660], outline=(255, 240, 200, 160), width=5)
    img = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
    img = sigil(img, 540, 1180, 210, col="#7df9ff", runes=12, seed=66)
    # dunes
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(0, 1620), (380, 1500), (760, 1640), (1080, 1540), (1080, 1920), (0, 1920)],
              fill=(26, 14, 52, 255))
    d.line([0, 1620, 380, 1500, 760, 1640, 1080, 1540], fill=(255, 150, 200, 140), width=3)
    img = traveller(img, 700, 1700, s=1.15, staff=True)
    return vignette(img)

def scene7():  # the sanctum: staff raised, light burst
    img = Image.fromarray(vgrad([(0.0, C("#05010f")), (0.55, C("#2a0a4d")),
                                 (1.0, C("#0a0518"))]))
    img = nebula(img, [(0.5, 0.3, 0.6, (140, 60, 210))], seed=77)
    img = stars(img, 300, seed=77)
    # crystal arch
    for (x, yb, w, h, c1, c2, t) in [
            (80, 1560, 170, 780, C("#7a5cff"), C("#cfc2ff"), 0.18),
            (1000, 1560, 170, 780, C("#7a5cff"), C("#cfc2ff"), -0.18),
            (230, 1580, 110, 420, C("#1fd6c9"), C("#b8fff4"), 0.1),
            (850, 1580, 110, 420, C("#ff5e9e"), C("#ffc2dd"), -0.1)]:
        img = crystal(img, x, yb, w, h, c1, c2, t)
    img = sigil(img, 540, 560, 260, col="#ffd76a", runes=16, seed=77)
    # light burst rays from the staff orb
    def rays(d):
        ox, oy = 600, 1080
        for k in range(24):
            a = 2 * math.pi * k / 24
            L = 900 if k % 2 == 0 else 520
            d.line([ox, oy, ox + L * math.cos(a), oy + L * math.sin(a)],
                   fill=C("#ffe9a8"), width=7)
    img = glow_draw(img, rays, blur=16, gain=0.85)
    img = glow_draw(img, lambda d: d.ellipse([540, 1020, 660, 1140], fill=C("#ffffff")), blur=26, gain=1.2)
    img = ground(img, 1560, C("#120a2e"), C("#030208"))
    img = traveller(img, 540, 1620, s=1.05, staff=True)
    return vignette(img)

def scene8():  # FINALE: traveller returns under the great sun + galaxy
    img = Image.fromarray(vgrad([(0.0, C("#0b0626")), (0.45, C("#3b1160")),
                                 (0.72, C("#8a2a6d")), (1.0, C("#160a33"))]))
    img = nebula(img, [(0.2, 0.25, 0.55, (190, 60, 160)), (0.8, 0.18, 0.5, (60, 120, 220)),
                        (0.55, 0.42, 0.6, (230, 90, 140))], seed=88)
    img = stars(img, 560, seed=88)
    img = chrome_sun(img, 540, 700, 420)
    # galaxy swirl: concentric glowing arcs
    def swirl(d):
        for k in range(9):
            r0 = 60 + k * 42
            d.arc([540 - r0, 700 - r0, 540 + r0, 700 + r0], 20 + k * 38, 200 + k * 38,
                  fill=C("#bfefff") if k % 2 else C("#ffb3dd"), width=6)
    img = glow_draw(img, swirl, blur=8, gain=0.9)
    img = sigil(img, 540, 700, 470, col="#ffd76a", runes=16, seed=88)
    img = ground(img, 1420, C("#1c0f3d"), C("#05030f"), reflect=(540, 1520, 300, "#ff5e9e"))
    # cliff
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(0, 1560), (420, 1480), (700, 1560), (1080, 1500), (1080, 1920), (0, 1920)],
              fill=(18, 10, 40, 255))
    img = traveller(img, 540, 1560, s=1.3, staff=True)
    img = glow_draw(img, lambda d: d.ellipse([480, 1180, 600, 1300], fill=C("#ffd76a")), blur=24, gain=0.9)
    return vignette(img)

SCENES = [scene1, scene2, scene3, scene4, scene5, scene6, scene7, scene8]

# ---------- original synth score ----------
def note_freq(midi):
    return 440.0 * 2 ** ((midi - 69) / 12.0)

def synth_audio(path, seconds, sr=44100):
    """Dreamy 80s New Age pad: slow chord washes + pentatonic bell arpeggio.
    All synthesized here from sine partials; no samples, no borrowed music."""
    t = np.arange(int(seconds * sr)) / sr
    out = np.zeros_like(t)
    # chord washes, one per 14 s: Am9 - Fmaj7 - Cmaj7 - Gadd9
    chords = [[57, 60, 64, 67, 71], [53, 57, 60, 64], [48, 52, 55, 59, 60], [55, 59, 62, 66, 69]]
    seg = seconds / 4.0
    for ci, chord in enumerate(chords):
        start = int(ci * seg * sr); end = int(min((ci + 1) * seg, seconds) * sr)
        tt = t[start:end]
        env = np.minimum(1.0, (tt - tt[0]) / 2.5) * np.minimum(1.0, (tt[-1] - tt) / 2.5 + 0.15)
        env = np.clip(env, 0, 1)
        for m in chord:
            f = note_freq(m)
            for mult, amp in [(1, 0.5), (2, 0.22), (3, 0.10)]:
                ph = 2 * np.pi * f * mult * tt + 0.4 * np.sin(2 * np.pi * 0.07 * tt + m)
                out[start:end] += amp * env * np.sin(ph) * 0.10
    # pentatonic bell arpeggio (A C D E G across octaves), slow random walk
    penta = [69, 72, 74, 76, 79, 81, 84, 86, 88]
    r = random.Random(7)
    idx = 4
    step = 0.55
    tt0 = 0.0
    while tt0 < seconds - 1.0:
        idx = max(0, min(len(penta) - 1, idx + r.choice([-2, -1, -1, 1, 1, 2])))
        f = note_freq(penta[idx])
        s0 = int(tt0 * sr); s1 = int(min(tt0 + 2.6, seconds) * sr)
        tt = t[s0:s1]
        decay = np.exp(-(tt - tt0) * 1.6)
        out[s0:s1] += 0.30 * decay * (np.sin(2 * np.pi * f * tt) +
                                      0.35 * np.sin(2 * np.pi * f * 2.76 * tt) * np.exp(-(tt - tt0) * 3.0))
        tt0 += step * r.choice([1, 1, 1, 2])
    # soft sub root + gentle swell
    out += 0.10 * np.sin(2 * np.pi * 55.0 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * t / seconds * 2))
    peak = np.max(np.abs(out))
    out = (out / peak * 0.72) if peak > 0 else out
    stereo = np.stack([out, out * 0.985], axis=1)
    pcm = (np.clip(stereo, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path

# ---------- assembly ----------
def run(cmd, cwd=None):
    print("+", " ".join(cmd))
    subprocess.run(cmd, cwd=cwd, check=True)

def build():
    print("rendering 8 shots ...")
    for i, fn in enumerate(SCENES):
        p = os.path.join(FRAMES, f"scene-{i}.png")
        fn().save(p)
        print("  shot", i, "->", p)
    shot = 7.5
    fade = 0.6
    clips = []
    for i in range(8):
        clip = os.path.join(FRAMES, f"clip-{i}.mp4")
        zin = i % 2 == 0
        z = f"min(1+0.0012*on,1.20)" if zin else f"max(1.20-0.0012*on,1.0)"
        run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", "24",
             "-i", os.path.join(FRAMES, f"scene-{i}.png"),
             "-vf", f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=180:s=1080x1920:fps=24",
             "-frames:v", "180", "-c:v", "libx264", "-pix_fmt", "yuv420p", clip])
        clips.append(clip)
    # crossfade chain
    inputs, filt = [], []
    for c in clips:
        inputs += ["-i", c]
    prev = "[0:v]"
    total = shot
    for k in range(1, 8):
        off = shot * k - fade * k
        out_lbl = f"[x{k}]"
        filt.append(f"{prev}[{k}:v]xfade=transition=fade:duration={fade}:offset={off:.2f}{out_lbl}")
        prev = out_lbl
        total = off + shot
    xvid = os.path.join(FRAMES, "xfade.mp4")
    run(["ffmpeg", "-v", "error", "-y"] + inputs +
        ["-filter_complex", ";".join(filt),
         "-map", prev, "-c:v", "libx264", "-pix_fmt", "yuv420p", xvid])
    print("video-only duration ~ %.1fs" % total)
    audio = os.path.join(FRAMES, "score.wav")
    synth_audio(audio, total)
    video = os.path.join(HERE, "video.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-i", xvid, "-i", audio,
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
         "-movflags", "+faststart", "-shortest", video])
    # keyframes sheet with the EXACT commands from the brief
    d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", video], capture_output=True, text=True, check=True)
    dur = float(d.stdout.strip())
    for i in range(8):
        tt = (i + 0.5) * dur / 8
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{tt:.3f}", "-i", video,
             "-frames:v", "1", "-vf",
             "scale=248:441:force_original_aspect_ratio=decrease,pad=248:441:(ow-iw)/2:(oh-ih)/2:black",
             os.path.join(HERE, f"still-{i}.png")])
    sheet = os.path.join(HERE, "keyframes.jpg")
    run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(HERE, "still-%d.png"),
         "-vf", "tile=4x2:padding=4:color=black", "-frames:v", "1", "-q:v", "3", sheet])
    for i in range(8):
        os.remove(os.path.join(HERE, f"still-{i}.png"))
    print("duration: %.2fs" % dur)
    print("video:", video, os.path.getsize(video), "bytes")
    print("sheet:", sheet, os.path.getsize(sheet), "bytes")
    print(video)

if __name__ == "__main__":
    build()
