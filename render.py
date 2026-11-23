"""Renders the OpenRAGE trailer frame by frame with Pillow and pipes it into ffmpeg.

    python3 music_v1.py out/music-v1.wav
    python3 render.py out/openrage-trailer.mp4 out/music-v1.wav
    python3 render.py out/preview --preview        # stills only

Timeline is in bars of the soundtrack (100 BPM, 2.4 s per bar).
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
BAR = 2.4
TOTAL = 22 * BAR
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


# ---------------------------------------------------------------- scenes
def scene_intro(f, t):
    # bar 0: "January 2022." / bar 1: "Modding never stopped."
    a, dy = reveal(t, 0.3, 2.3)
    text(f, "JANUARY 2022", W / 2, 420, "Inter-SemiBold.ttf", 30, ORANGE, a, "c", dy, tracking=8)
    text(f, "OpenIV ships its last release.", W / 2, 475, "InterDisplay-Bold.ttf", 76, FG, a, "c", dy)
    a, dy = reveal(t, 2.5, 4.75, 30)
    text(f, "But modding never stopped.", W / 2, 490, "InterDisplay-Bold.ttf", 76, FG, a, "c", dy)


def scene_logo(f, t):
    s, e = 2 * BAR, 4 * BAR
    if not (s <= t <= e):
        return
    lt = t - s
    a = fade(t, s, e, 0.15, 0.4)
    # flash on the hit
    fl = clamp(1 - lt / 0.5) * 0.55
    if fl > 0:
        f.alpha_composite(Image.new("RGBA", (W, H), (255, 140, 60, int(255 * fl))))
    sc = 1.25 - 0.25 * ease_out(lt / 0.8) + 0.03 * lt
    size = int(200 * sc)
    lg = logo(size)
    paste(f, lg, W / 2 - size / 2, 300 - (size - 200) / 2, a)
    a2, dy = reveal(t, s + 0.35, e, 30)
    text(f, "OpenRAGE", W / 2, 540, "InterDisplay-Black.ttf", 150, FG, a2, "c", dy)
    a3, dy = reveal(t, s + 0.8, e, 20)
    text(f, "The open-source successor to OpenIV", W / 2, 735, "InterDisplay-Medium.ttf", 46, MUTED, a3, "c", dy)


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


def scene_features(f, t):
    for i, (img, kicker, title, sub, focus, right) in enumerate(FEATURES):
        s = (4 + 2 * i) * BAR
        e = s + 2 * BAR
        if not (s - 0.1 <= t <= e + 0.1):
            continue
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
        zoom = 1.0 + 0.16 * ease_in_out(lt / (2 * BAR))
        card(f, img, cx, cy, cw, zoom, focus, a)
        # text block
        base = 330
        ak, dyk = reveal(t, s + 0.2, e - 0.05, 25)
        text(f, kicker, tx, base, "Inter-Bold.ttf", 26, ORANGE, ak, dy=dyk, tracking=7)
        bar_a = ak
        if bar_a > 0:
            d = ImageDraw.Draw(f)
            ln = 60 * ease_out((lt - 0.2) / 0.6)
            d.rectangle((tx, base - 22, tx + ln, base - 18), fill=ORANGE + (int(255 * bar_a),))
        for j, line in enumerate(title):
            al, dyl = reveal(t, s + 0.35 + 0.12 * j, e - 0.05, 35)
            text(f, line, tx, base + 50 + j * 86, "InterDisplay-ExtraBold.ttf", 76, FG, al, dy=dyl)
        for j, line in enumerate(sub):
            al, dyl = reveal(t, s + 0.7 + 0.08 * j, e - 0.05, 20)
            text(f, line, tx, base + 255 + j * 46, "InterDisplay-Regular.ttf", 34, MUTED, al, dy=dyl)


RAPID = [
    ("COMPATIBLE", "Your OpenIV mods folder just works."),
    ("PACKAGES", "Install .oiv packages."),
    ("SAFE", "Every change can be undone."),
    ("EXTENSIBLE", "Sandboxed WebAssembly plugins."),
    ("GAMES", "GTA V  ·  Red Dead Redemption 2  ·  GTA IV"),
    ("NEXT", "Ready for GTA VI on PC."),
]


@lru_cache(None)
def navmesh_bg():
    im = shot("nav-mesh.png").resize((W, int(W * 798 / 1155)), Image.BICUBIC)
    im = im.crop((0, (im.height - H) // 2, W, (im.height - H) // 2 + H))
    im = im.filter(ImageFilter.GaussianBlur(6)).convert("RGBA")
    dark = Image.new("RGBA", (W, H), BG + (185,))
    im.alpha_composite(dark)
    return im


def scene_rapid(f, t):
    s, e = 16 * BAR, 19 * BAR
    if not (s <= t <= e):
        return
    a = fade(t, s, e, 0.3, 0.2)
    bgi = navmesh_bg()
    zoom = 1 + 0.08 * (t - s) / (e - s)
    w2, h2 = int(W * zoom), int(H * zoom)
    z = bgi.resize((w2, h2), Image.BILINEAR).crop(((w2 - W) // 2, (h2 - H) // 2, (w2 - W) // 2 + W, (h2 - H) // 2 + H))
    paste(f, z, 0, 0, a)
    step = (e - s) / len(RAPID)
    for i, (k, line) in enumerate(RAPID):
        cs = s + i * step
        ce = cs + step
        if not (cs <= t <= ce):
            continue
        p = ease_out((t - cs) / 0.35)
        al = min(p, clamp((ce - t) / 0.12))
        dx = (1 - p) * 60
        text(f, k, W / 2, 440, "Inter-Bold.ttf", 28, ORANGE, al, "c", tracking=9)
        size = 84 if len(line) < 34 else 70
        text(f, line, W / 2 + dx, 495, "InterDisplay-ExtraBold.ttf", size, FG, al, "c")
        # progress dots
        for j in range(len(RAPID)):
            col = ORANGE if j == i else (90, 92, 100)
            ImageDraw.Draw(f).ellipse((W / 2 - 75 + j * 30 - 5, 660, W / 2 - 75 + j * 30 + 5, 670), fill=col + (255,))


def scene_end(f, t):
    s = 19 * BAR
    if t < s:
        return
    lt = t - s
    fl = clamp(1 - lt / 0.6) * 0.5
    if fl > 0:
        f.alpha_composite(Image.new("RGBA", (W, H), (255, 140, 60, int(255 * fl))))
    a = fade(t, s, TOTAL + 1, 0.2, 0.1)
    paste(f, logo(150), W / 2 - 75, 200, a)
    a2, dy = reveal(t, s + 0.2, TOTAL + 1, 25)
    text(f, "OpenRAGE", W / 2, 370, "InterDisplay-Black.ttf", 130, FG, a2, "c", dy)
    a3, dy = reveal(t, s + 0.6, TOTAL + 1, 20)
    text(f, "Mod GTA V. Explore Red Dead Redemption 2. On Linux and Windows.", W / 2, 545,
         "InterDisplay-Medium.ttf", 40, MUTED, a3, "c", dy)
    a4, dy = reveal(t, s + 1.1, TOTAL + 1, 20)
    # pill with the URL
    url = "two-play.github.io/openrage"
    lay = text_layer(url, "InterDisplay-Bold.ttf", 44, FG)
    pw, ph = lay.width + 80, 90
    px, py = W / 2 - pw / 2, 660 + dy
    pill = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    ImageDraw.Draw(pill).rounded_rectangle((0, 0, pw - 1, ph - 1), ph // 2, fill=ORANGE + (255,))
    paste(f, pill, px, py, a4)
    paste(f, lay, px + 40, py + 17, a4)
    a5, dy = reveal(t, s + 1.5, TOTAL + 1, 10)
    text(f, "FREE  ·  OPEN SOURCE  ·  GPL-3.0", W / 2, 800, "Inter-SemiBold.ttf", 26, FG, a5, "c", dy, tracking=6)
    text(f, "Independent community project. Not affiliated with or endorsed by Rockstar Games, Take-Two Interactive or the OpenIV team. No game files included.",
         W / 2, 1010, "Inter-Regular.ttf", 19, (110, 112, 120), a5, "c")
    # final fade to black
    fb = clamp((t - (TOTAL - 1.2)) / 1.2)
    if fb > 0:
        f.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * fb))))


def render(t):
    f = BG_IMG.copy()
    if t < 2 * BAR:
        scene_intro(f, t)
    scene_logo(f, t)
    scene_features(f, t)
    scene_rapid(f, t)
    scene_end(f, t)
    fi = clamp(1 - t / 0.8)
    if fi > 0:
        f.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * fi))))
    return f.convert("RGB")


def main():
    out = sys.argv[1]
    if "--preview" in sys.argv:
        os.makedirs(out, exist_ok=True)
        for sec in [1.5, 3.8, 6.0, 9.0, 11.5, 13, 17.5, 22, 27, 32, 37, 39.5, 41, 43, 47, 50]:
            render(sec).save(os.path.join(out, f"f{sec:05.1f}.png"))
        return
    n = int(TOTAL * FPS)
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-i", sys.argv[2], "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
         "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-c:a", "aac",
         "-b:a", "192k", "-shortest", out],
        stdin=subprocess.PIPE,
    )
    for i in range(n):
        ff.stdin.write(render(i / FPS).tobytes())
        if i % 150 == 0:
            print(f"{i}/{n}", flush=True)
    ff.stdin.close()
    ff.wait()
    print("done", out)


if __name__ == "__main__":
    main()
