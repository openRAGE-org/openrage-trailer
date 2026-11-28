"""Renders the OpenRAGE trailer frame by frame with Pillow and pipes it into ffmpeg.

    python3 render.py OUT.mp4 AUDIO --cut classic|long|short
    python3 render.py out/preview --preview --cut long     # stills only

Cuts (all times in seconds, see CUTS below):
  classic  52.8 s, for the synthesised tracks (100 BPM, 2.4 s bars)
  long     60 s, for a 120 BPM track with 2 s bars (built on "Fluctuation 5 (60)")
  short    30 s, same grid as long, without the intro
  gta6     30 s for "Neutrality 7 (30)" (120 BPM): opens on GTA VI, GTA VI highlight on the peak at 20 s
"""
import math
import os
import subprocess
import sys
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.join(HERE, "assets", "screenshots")
W, H, FPS = 1920, 1080, 30
ORANGE = (234, 88, 12)
ORANGE_D = (194, 65, 12)
FG = (245, 245, 247)
MUTED = (160, 163, 172)
BG = (12, 13, 16)

FD = "/usr/share/fonts/rsms-inter-fonts/"


@lru_cache(None)
def font(name, size):
    return ImageFont.truetype(FD + name, size)


# ---------------------------------------------------------------- helpers
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_in_out(x):
    x = clamp(x)
    return 3 * x * x - 2 * x * x * x


def fade(t, start, end, fin=0.35, fout=0.35):
    """0..1 visibility of a block that lives from start to end."""
    if t < start or t > end:
        return 0.0
    a = clamp((t - start) / fin) if fin else 1.0
    b = clamp((end - t) / fout) if fout else 1.0
    return min(ease_out(a), ease_in_out(b))


@lru_cache(None)
def text_layer(text, fname, size, color, tracking=0):
    f = font(fname, size)
    if tracking:
        widths = [f.getlength(c) + tracking for c in text]
        w = int(sum(widths)) + 4
    else:
        w = int(f.getlength(text)) + 4
    asc, desc = f.getmetrics()
    im = Image.new("RGBA", (w, asc + desc + 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if tracking:
        x = 0
        for c, cw in zip(text, widths):
            d.text((x, 0), c, font=f, fill=color)
            x += cw
    else:
        d.text((0, 0), text, font=f, fill=color)
    return im


def paste(frame, layer, x, y, alpha=1.0):
    if alpha <= 0.003:
        return
    if alpha < 0.999:
        a = layer.getchannel("A").point(lambda v: int(v * alpha))
        layer = layer.copy()
        layer.putalpha(a)
    frame.alpha_composite(layer, (int(x), int(y)))


def text(frame, s, x, y, fname, size, color=FG, alpha=1.0, anchor="l", dy=0, tracking=0):
    lay = text_layer(s, fname, size, color, tracking)
    if anchor == "c":
        x -= lay.width / 2
    elif anchor == "r":
        x -= lay.width
    paste(frame, lay, x, y + dy, alpha)
    return lay.width


def reveal(t, start, end, offset=40):
    """alpha and vertical offset for a line that slides up into place."""
    a = fade(t, start, end)
    p = ease_out((t - start) / 0.6)
    return a, (1 - p) * offset


# ---------------------------------------------------------------- backgrounds
def make_bg():
    bg = Image.new("RGB", (W, H), BG)
    glow = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(glow)
    d.ellipse((-500, 300, 900, 1500), fill=70)
    d.ellipse((1300, -500, 2500, 500), fill=40)
    glow = glow.filter(ImageFilter.GaussianBlur(260))
    tint = Image.new("RGB", (W, H), ORANGE_D)
    bg = Image.composite(tint, bg, glow)
    # faint grid
    g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(g)
    for x in range(0, W, 80):
        gd.line((x, 0, x, H), fill=(255, 255, 255, 7))
    for y in range(0, H, 80):
        gd.line((0, y, W, y), fill=(255, 255, 255, 7))
    out = bg.convert("RGBA")
    out.alpha_composite(g)
    return out


BG_IMG = make_bg()
LOGO = Image.open(os.path.join(HERE, "assets", "logo.png")).convert("RGBA")


@lru_cache(None)
def logo(size):
    return LOGO.resize((size, size), Image.LANCZOS)


@lru_cache(None)
def shot(name):
    return Image.open(os.path.join(IMG, name)).convert("RGB")


@lru_cache(None)
def rounded_mask(w, h, r):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255)
    return m


@lru_cache(None)
def shadow(w, h, r):
    pad = 90
    s = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(s).rounded_rectangle((pad, pad + 25, pad + w, pad + h + 25), r, fill=(0, 0, 0, 200))
    return s.filter(ImageFilter.GaussianBlur(40)), pad


def card(frame, name, x, y, w, zoom, focus, alpha):
    """Screenshot in a rounded window, slowly zooming towards `focus` (fx, fy in 0..1)."""
    src = shot(name)
    h = int(w * src.height / src.width)
    # crop for zoom
    cw, ch = src.width / zoom, src.height / zoom
    fx, fy = focus
    cx = clamp(fx * src.width - cw / 2, 0, src.width - cw)
    cy = clamp(fy * src.height - ch / 2, 0, src.height - ch)
    im = src.resize((w, h), Image.BICUBIC, box=(cx, cy, cx + cw, cy + ch)).convert("RGBA")
    r = 14
    sh, pad = shadow(w, h, r)
    paste(frame, sh, x - pad, y - pad, alpha)
    im.putalpha(rounded_mask(w, h, r).point(lambda v: int(v * alpha)))
    frame.alpha_composite(im, (int(x), int(y)))
    # thin border
    bd = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(bd).rounded_rectangle((0, 0, w - 1, h - 1), r, outline=(255, 255, 255, int(40 * alpha)), width=1)
    frame.alpha_composite(bd, (int(x), int(y)))


# ---------------------------------------------------------------- timeline
FEATURES = [
    # file, kicker, title lines, sub lines, focus, card on right?
    ("overview-dark.png", "EXPLORE", ["Every archive.", "Like a folder."],
     ["Even nested archives open instantly,", "as a list or as icons."], (0.2, 0.25), True),
    ("model-viewer.png", "PREVIEW", ["Models in", "full 3D."],
     ["Vehicles, props and peds, with", "their parts and materials."], (0.45, 0.5), False),
    ("ped-animation.png", "ANIMATE", ["Watch it", "move."],
     ["Play animations right", "in the viewer."], (0.42, 0.45), True),
    ("textures.png", "TEXTURES", ["Every texture", "at a glance."],
     ["Whole texture dictionaries,", "even inside models."], (0.6, 0.55), False),
    ("text-search.png", "SEARCH", ["The whole game.", "In milliseconds."],
     ["Names, hashes and full text", "across every archive."], (0.45, 0.3), True),
    ("xml-view.png", "METADATA", ["Readable,", "at last."],
     ["Placements, meta files and game", "text, shown as clean XML."], (0.3, 0.3), False),
]

RAPID = {
    "compat": ("COMPATIBLE", "Your OpenIV mods and .oiv packages just work."),
    "undo": ("SAFE", "Every change can be undone."),
    "plugins": ("EXTENSIBLE", "Sandboxed WebAssembly plugins."),
    "games": ("GAMES", "GTA V  ·  Red Dead Redemption 2  ·  GTA IV"),
    "platforms": ("CROSS-PLATFORM", "Windows  ·  Linux  ·  macOS"),
    "next": ("NEXT", "Ready for GTA VI on PC."),
}
ALL_RAPID = ["compat", "undo", "plugins", "games", "platforms", "next"]


def even(start, length, items):
    """Place items back to back, `length` seconds each, from `start`."""
    return [(it, start + i * length, start + (i + 1) * length) for i, it in enumerate(items)]


CUTS = {
    "classic": dict(
        total=52.8, flash=0.55, end_flash=0.5,
        intro=[(0.0, 2.4, "JANUARY 2022", "OpenIV ships its last release."),
               (2.4, 4.8, None, "But modding never stopped.")],
        logo=(4.8, 9.6),
        features=even(9.6, 4.8, range(6)),
        rapid=(38.4, 45.6, ALL_RAPID),
        end=45.6,
    ),
    # 120 BPM, 2 s bars; the track opens up at 8 s, changes again at 40 s, rings out from ~57 s
    "long": dict(
        total=60.0, flash=0.3, end_flash=0.27,
        intro=[(0.0, 4.0, "JANUARY 2022", "OpenIV ships its last release."),
               (4.0, 8.0, None, "But modding never stopped.")],
        logo=(8.0, 12.0),
        features=even(12.0, 4.0, range(6)),
        rapid=(36.0, 48.0, ALL_RAPID),
        end=48.0,
    ),
    "short": dict(
        total=30.0, flash=0.0, end_flash=0.0,
        intro=[],
        logo=(0.0, 4.0),
        features=even(4.0, 4.0, [0, 1, 4]),
        rapid=(16.0, 22.0, ["compat", "games", "platforms"]),
        end=22.0,
    ),
    # "Neutrality 7 (30)": 120 BPM, quiet until the drop at 4.0 s, peak at 20 s, final hit ~28 s.
    # Opens on GTA VI (hook), pays it off on the peak.
    "gta6": dict(
        total=30.0, flash=0.45, end_flash=0.0,
        intro=[],
        hook=(0.0, 4.0),
        logo=(4.0, 8.0),
        features=even(8.0, 4.0, [0, 1, 4]),
        gta6=(20.0, 26.0),
        end_line="Explore GTA VI. Mod GTA V. On Windows, Linux and macOS.",
        end=26.0,
    ),
}
CUT = CUTS["classic"]


def flash(f, lt, strength, length=0.5):
    fl = clamp(1 - lt / length) * strength
    if fl > 0:
        f.alpha_composite(Image.new("RGBA", (W, H), (255, 140, 60, int(255 * fl))))


# ---------------------------------------------------------------- scenes
def scene_intro(f, t):
    for n, (s, e, kicker, line) in enumerate(CUT["intro"]):
        a, dy = reveal(t, s + (0.3 if n == 0 else 0.1), e - 0.08, 35 if kicker else 30)
        if kicker:
            text(f, kicker, W / 2, 420, "Inter-SemiBold.ttf", 30, ORANGE, a, "c", dy, tracking=8)
        text(f, line, W / 2, 475 if kicker else 490, "InterDisplay-Bold.ttf", 76, FG, a, "c", dy)


def scene_logo(f, t):
    s, e = CUT["logo"]
    if not (s <= t <= e):
        return
    lt = t - s
    a = fade(t, s, e, 0.15, 0.4)
    flash(f, lt, CUT["flash"])
    sc = 1.25 - 0.25 * ease_out(lt / 0.8) + 0.03 * lt
    size = int(200 * sc)
    paste(f, logo(size), W / 2 - size / 2, 300 - (size - 200) / 2, a)
    a2, dy = reveal(t, s + 0.35, e, 30)
    text(f, "OpenRAGE", W / 2, 540, "InterDisplay-Black.ttf", 150, FG, a2, "c", dy)
    a3, dy = reveal(t, s + 0.8, e, 20)
    text(f, "The open-source successor to OpenIV", W / 2, 735, "InterDisplay-Medium.ttf", 46, MUTED, a3, "c", dy)


def scene_features(f, t):
    for slot, (i, s, e) in enumerate(CUT["features"]):
        if not (s - 0.1 <= t <= e + 0.1):
            continue
        img, kicker, title, sub, focus, _ = FEATURES[i]
        right = slot % 2 == 0  # alternate sides in every cut
        lt = t - s
        a = fade(t, s, e, 0.45, 0.35)
        src = shot(img)
        cw = 1060
        chh = int(cw * src.height / src.width)
        slide = (1 - ease_out(lt / 0.9)) * 120
        out = ease_in_out((t - (e - 0.35)) / 0.35) * 80
        if right:
            cx = W - cw - 80 + slide - out
            tx = 100
        else:
            cx = 80 - slide + out
            tx = cw + 80 + 80
        cy = (H - chh) / 2 + 10
        zoom = 1.0 + 0.16 * ease_in_out(lt / (e - s))
        card(f, img, cx, cy, cw, zoom, focus, a)
        base = 330
        ak, dyk = reveal(t, s + 0.2, e - 0.05, 25)
        text(f, kicker, tx, base, "Inter-Bold.ttf", 26, ORANGE, ak, dy=dyk, tracking=7)
        if ak > 0:
            ln = 60 * ease_out((lt - 0.2) / 0.6)
            ImageDraw.Draw(f).rectangle((tx, base - 22, tx + ln, base - 18), fill=ORANGE + (int(255 * ak),))
        for j, line in enumerate(title):
            al, dyl = reveal(t, s + 0.35 + 0.12 * j, e - 0.05, 35)
            text(f, line, tx, base + 50 + j * 86, "InterDisplay-ExtraBold.ttf", 76, FG, al, dy=dyl)
        for j, line in enumerate(sub):
            al, dyl = reveal(t, s + 0.7 + 0.08 * j, e - 0.05, 20)
            text(f, line, tx, base + 255 + j * 46, "InterDisplay-Regular.ttf", 34, MUTED, al, dy=dyl)


@lru_cache(None)
def navmesh_bg():
    im = shot("nav-mesh.png").resize((W, int(W * 798 / 1155)), Image.BICUBIC)
    im = im.crop((0, (im.height - H) // 2, W, (im.height - H) // 2 + H))
    im = im.filter(ImageFilter.GaussianBlur(6)).convert("RGBA")
    im.alpha_composite(Image.new("RGBA", (W, H), BG + (185,)))
    return im


def scene_rapid(f, t):
    if "rapid" not in CUT:
        return
    s, e, keys = CUT["rapid"]
    if not (s <= t <= e):
        return
    a = fade(t, s, e, 0.3, 0.2)
    zoom = 1 + 0.08 * (t - s) / (e - s)
    w2, h2 = int(W * zoom), int(H * zoom)
    z = navmesh_bg().resize((w2, h2), Image.BILINEAR).crop(
        ((w2 - W) // 2, (h2 - H) // 2, (w2 - W) // 2 + W, (h2 - H) // 2 + H))
    paste(f, z, 0, 0, a)
    step = (e - s) / len(keys)
    for i, key in enumerate(keys):
        k, line = RAPID[key]
        cs, ce = s + i * step, s + (i + 1) * step
        if not (cs <= t <= ce):
            continue
        p = ease_out((t - cs) / 0.35)
        al = min(p, clamp((ce - t) / 0.15))
        dx = (1 - p) * 60
        text(f, k, W / 2, 440, "Inter-Bold.ttf", 28, ORANGE, al, "c", tracking=9)
        size = 84 if len(line) < 34 else 70
        text(f, line, W / 2 + dx, 495, "InterDisplay-ExtraBold.ttf", size, FG, al, "c")
        x0 = W / 2 - (len(keys) - 1) * 15
        for j in range(len(keys)):
            col = ORANGE if j == i else (90, 92, 100)
            ImageDraw.Draw(f).ellipse((x0 + j * 30 - 5, 660, x0 + j * 30 + 5, 670), fill=col + (255,))


def scene_end(f, t):
    s, total = CUT["end"], CUT["total"]
    if t < s:
        return
    lt = t - s
    flash(f, lt, CUT["end_flash"], 0.6)
    a = fade(t, s, total + 1, 0.2, 0.1)
    paste(f, logo(150), W / 2 - 75, 200, a)
    a2, dy = reveal(t, s + 0.2, total + 1, 25)
    text(f, "OpenRAGE", W / 2, 370, "InterDisplay-Black.ttf", 130, FG, a2, "c", dy)
    a3, dy = reveal(t, s + 0.6, total + 1, 20)
    line = CUT.get("end_line", "Mod GTA V. Explore Red Dead Redemption 2. On Windows, Linux and macOS.")
    text(f, line, W / 2, 545,
         "InterDisplay-Medium.ttf", 40, MUTED, a3, "c", dy)
    a4, dy = reveal(t, s + 1.1, total + 1, 20)
    url = "two-play.github.io/openrage"
    lay = text_layer(url, "InterDisplay-Bold.ttf", 44, FG)
    pw, ph = lay.width + 80, 90
    px, py = W / 2 - pw / 2, 660 + dy
    pill = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    ImageDraw.Draw(pill).rounded_rectangle((0, 0, pw - 1, ph - 1), ph // 2, fill=ORANGE + (255,))
    paste(f, pill, px, py, a4)
    paste(f, lay, px + 40, py + 17, a4)
    a5, dy = reveal(t, s + 1.5, total + 1, 10)
    text(f, "FREE  ·  OPEN SOURCE  ·  GPL-3.0", W / 2, 800, "Inter-SemiBold.ttf", 26, FG, a5, "c", dy, tracking=6)
    text(f, "Independent community project. Not affiliated with or endorsed by Rockstar Games, Take-Two Interactive or the OpenIV team. No game files included.",
         W / 2, 1010, "Inter-Regular.ttf", 19, (110, 112, 120), a5, "c")
    fb = clamp((t - (total - 1.2)) / 1.2)
    if fb > 0:
        f.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * fb))))


@lru_cache(None)
def glow_disc(r, color, blur):
    pad = blur * 3
    im = Image.new("RGBA", (2 * (r + pad), 2 * (r + pad)), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((pad, pad, pad + 2 * r, pad + 2 * r), fill=color)
    return im.filter(ImageFilter.GaussianBlur(blur))


@lru_cache(None)
def ring(r, width, alpha):
    im = Image.new("RGBA", (2 * r + 4, 2 * r + 4), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((2, 2, 2 * r + 2, 2 * r + 2), outline=ORANGE + (alpha,), width=width)
    return im


def scene_gta6(f, t):
    """GTA VI highlight: big title on a glow that pulses with the beat (120 BPM)."""
    if "gta6" not in CUT:
        return
    s, e = CUT["gta6"]
    if not (s <= t <= e):
        return
    lt = t - s
    a = fade(t, s, e, 0.05, 0.3)
    # darker stage
    paste(f, Image.new("RGBA", (W, H), (6, 6, 8, 170)), 0, 0, a)
    # glow pulsing on each beat
    beat = (lt % 0.5) / 0.5
    pulse = 0.75 + 0.25 * (1 - ease_out(beat))
    g = glow_disc(330, ORANGE_D + (150,), 120)
    paste(f, g, W / 2 - g.width / 2, 470 - g.height / 2, a * pulse)
    # rings expanding from the centre on every bar (2 s)
    for k in range(3):
        rp = ((lt + k * 0.67) % 2.0) / 2.0
        r = int(220 + 520 * rp)
        rg = ring(r, 3, 255)
        paste(f, rg, W / 2 - rg.width / 2, 470 - rg.height / 2, a * 0.35 * (1 - rp))
    flash(f, lt, CUT["flash"] * 1.3, 0.6)
    ak, dyk = reveal(t, s + 0.05, e, 20)
    text(f, "EARLY SUPPORT", W / 2, 230, "Inter-Bold.ttf", 34, ORANGE, ak, "c", dyk, tracking=12)
    # big title, scaling in
    sc = 1.35 - 0.35 * ease_out(lt / 0.7) + 0.015 * lt
    size = int(260 * sc)
    lay = text_layer("GTA VI", "InterDisplay-Black.ttf", size, FG)
    paste(f, lay, W / 2 - lay.width / 2, 470 - lay.height / 2 - 20, a)
    al, dy = reveal(t, s + 0.6, e, 25)
    text(f, "Browse its archives today.", W / 2, 640, "InterDisplay-ExtraBold.ttf", 64, FG, al, "c", dy)
    al, dy = reveal(t, s + 1.0, e, 15)
    text(f, "More formats follow, update by update.", W / 2, 735,
         "InterDisplay-Regular.ttf", 34, MUTED, al, "c", dy)
    # already supported games as chips
    al, dy = reveal(t, s + 2.0, e, 10)
    text(f, "ALSO SUPPORTED", W / 2, 850, "Inter-SemiBold.ttf", 22, MUTED, al, "c", dy, tracking=7)
    chips = ["GTA V", "Red Dead Redemption 2", "GTA IV"]
    lays = [text_layer(c, "InterDisplay-SemiBold.ttf", 30, FG) for c in chips]
    widths = [l.width + 48 for l in lays]
    x = W / 2 - (sum(widths) + 20 * (len(chips) - 1)) / 2
    for j, (l, w) in enumerate(zip(lays, widths)):
        ac, dyc = reveal(t, s + 2.2 + 0.25 * j, e, 15)
        pill = Image.new("RGBA", (w, 58), (0, 0, 0, 0))
        ImageDraw.Draw(pill).rounded_rectangle((0, 0, w - 1, 57), 29, fill=(255, 255, 255, 18),
                                               outline=(255, 255, 255, 60), width=1)
        paste(f, pill, x, 895 + dyc, ac)
        paste(f, l, x + 24, 895 + dyc + 9, ac)
        x += w + 20


def scene_hook(f, t):
    """Cold open on GTA VI over the quiet intro of the track; cut to the logo on the drop."""
    if "hook" not in CUT:
        return
    s, e = CUT["hook"]
    if not (s <= t <= e):
        return
    lt = t - s
    out = clamp((e - t) / 0.12)  # hard-ish cut on the drop
    g = glow_disc(300, ORANGE_D + (130,), 130)
    breathe = 0.55 + 0.45 * ease_in_out(lt / (e - s))
    paste(f, g, W / 2 - g.width / 2, 470 - g.height / 2, breathe * out)
    for k in range(2):
        rp = ((lt + k * 1.0) % 2.0) / 2.0
        r = int(240 + 420 * rp)
        rg = ring(r, 2, 255)
        paste(f, rg, W / 2 - rg.width / 2, 470 - rg.height / 2, 0.25 * (1 - rp) * out * clamp(lt / 1.0))
    a = min(ease_out((lt - 0.2) / 1.2), out)
    size = int(230 + 40 * ease_out(lt / (e - s)))
    lay = text_layer("GTA VI", "InterDisplay-Black.ttf", size, FG)
    paste(f, lay, W / 2 - lay.width / 2, 470 - lay.height / 2 - 20, a)
    al, dy = reveal(t, s + 1.6, e, 20)
    text(f, "Explore it.", W / 2, 650, "InterDisplay-ExtraBold.ttf", 64, FG, min(al, out), "c", dy)
    al, dy = reveal(t, s + 2.4, e, 15)
    text(f, "Every archive, open in your hands.", W / 2, 745, "InterDisplay-Regular.ttf", 34, MUTED, min(al, out), "c", dy)


def render(t):
    f = BG_IMG.copy()
    scene_intro(f, t)
    scene_hook(f, t)
    scene_logo(f, t)
    scene_features(f, t)
    scene_rapid(f, t)
    scene_gta6(f, t)
    scene_end(f, t)
    fi = clamp(1 - t / 0.8)
    if fi > 0:
        f.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * fi))))
    return f.convert("RGB")


def preview_times():
    c = CUT
    ts = [(i[0] + i[1]) / 2 for i in c["intro"]] + [c["logo"][0] + 1.5]
    if "hook" in c:
        ts = [1.0, 3.5] + ts
    ts += [s + 2.0 for _, s, _ in c["features"]]
    if "rapid" in c:
        s, e, keys = c["rapid"]
        ts += [s + (i + 0.6) * (e - s) / len(keys) for i in range(len(keys))]
    if "gta6" in c:
        ts += [c["gta6"][0] + 0.3, c["gta6"][0] + 3.5]
    ts += [c["end"] + 3.0]
    return ts


def main():
    global CUT
    args = sys.argv[1:]
    cut = "classic"
    if "--cut" in args:
        i = args.index("--cut")
        cut = args[i + 1]
        del args[i : i + 2]
    CUT = CUTS[cut]
    out = args[0]
    if "--preview" in args:
        os.makedirs(out, exist_ok=True)
        for sec in preview_times():
            render(sec).save(os.path.join(out, f"{cut}-{sec:05.1f}.png"))
        return
    n = int(round(CUT["total"] * FPS))
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-i", args[1], "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
         "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-c:a", "aac",
         "-b:a", "192k", "-t", str(CUT["total"]), out],
        stdin=subprocess.PIPE,
    )
    for i in range(n):
        ff.stdin.write(render(i / FPS).tobytes())
        if i % 300 == 0:
            print(f"{cut} {i}/{n}", flush=True)
    ff.stdin.close()
    ff.wait()
    print("done", out)


if __name__ == "__main__":
    main()
