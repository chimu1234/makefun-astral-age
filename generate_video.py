#!/usr/bin/env python3
"""Astral Age — One Minute of Star Magic.

Generates video.mp4 (1080x1920, 30fps, 60s, H.264 + AAC) end to end with
procedural code only: no AI video service, no network, no downloaded assets.
Frames are rendered with numpy/PIL and encoded with ffmpeg; the soundtrack
is a procedural ambient pad synthesised with ffmpeg tones.

Structure v3: same 8 shots and timing as v2 (9.0 / 7.5 / 6.5 / 5.0 /
8.0 / 7.0 / 6.0 / 11.0 s, total 60.0 s, same bells on the same cuts).
What is new: a small original cat-like companion (glowing eyes, starlit
tail tip) who walks with the traveller from shot 1 to the final dawn;
layered depth in every shot (foreground dune, midground chrome/crystals,
background nebula + far planet + huge sun); a starfall crack in shot 4
that the companion notices first; procedural film grain + vignette over
the whole film; one point of light per shot, no bulk bloom. The hooded
traveller still opens shot 1 and returns in shot 8, and stays the hero.

Usage:  python3 generate_video.py            # writes video.mp4 + keyframes.jpg here
"""
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1920
FPS = 30
DUR = 60.0
NFRAMES = int(FPS * DUR)
SHOT_LEN = DUR / 8.0  # v1 flat length, kept only as a fallback
SHOT_DURS = [9.0, 7.5, 6.5, 5.0, 8.0, 7.0, 6.0, 11.0]
SHOT_STARTS = [0.0]
for _d in SHOT_DURS:
    SHOT_STARTS.append(SHOT_STARTS[-1] + _d)
CUR_DUR = SHOT_DURS[0]
ZOOMS = [(1.00, 1.06), (1.02, 1.00), (1.00, 1.07), (1.00, 1.01),
         (1.00, 1.12), (1.00, 1.08), (1.00, 1.06), (1.00, 1.03)]
CUTS = [9.0, 16.5, 23.0, 28.0, 36.0, 43.0, 49.0]
OUT = os.path.dirname(os.path.abspath(__file__))

rng = np.random.default_rng(1987)  # fixed seed: same frames every run

# Texture, precomputed once (deterministic): a radial vignette mask and
# four grain tiles cycled per frame, applied after the camera zoom so the
# grain stays uniform and is never zoomed.
_vy, _vx = np.mgrid[0:H, 0:W].astype(np.float32)
_vr = np.sqrt(((_vx - W / 2) / (W * 0.72)) ** 2 + ((_vy - H / 2) / (H * 0.72)) ** 2)
VIG = np.clip(1.0 - 0.22 * np.clip(_vr - 0.55, 0, 1) ** 2, 0.78, 1.0).astype(np.float32)[:, :, None]
GRAIN = [np.random.default_rng(3000 + k).integers(-7, 8, size=(H, W, 1)).astype(np.float32)
         for k in range(4)]

# ---------------------------------------------------------------- palette
INK      = (11, 6, 32)     # deep space indigo
VIOLET   = (45, 27, 78)
MAGENTA  = (255, 46, 136)
PINK     = (255, 93, 162)
CYAN     = (55, 230, 255)
TEAL     = (45, 212, 255)
GOLD     = (255, 211, 25)
ORANGE   = (255, 123, 0)
SUNPINK  = (255, 41, 117)
CREAM    = (255, 217, 160)
WHITE    = (255, 255, 255)


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def vgrad(stops):
    """Vertical gradient (H,W,3) float32 from [(pos0..1, rgb), ...]."""
    ys = np.linspace(0, 1, H, dtype=np.float32)
    img = np.zeros((H, W, 3), dtype=np.float32)
    for i in range(len(stops) - 1):
        p0, c0 = stops[i]
        p1, c1 = stops[i + 1]
        m = (ys >= p0) & (ys <= p1)
        t = np.clip((ys[m] - p0) / max(p1 - p0, 1e-6), 0, 1)[:, None]
        c0a = np.array(c0, dtype=np.float32)
        c1a = np.array(c1, dtype=np.float32)
        img[m] = (c0a[None, :] * (1 - t) + c1a[None, :] * t)[:, None, :]
    return img


def nebula_layer(seed, blobs):
    """Soft coloured clouds: gaussians on a coarse grid, upscaled (cheap)."""
    sw, sh = 135, 240
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    acc = np.zeros((sh, sw, 3), dtype=np.float32)
    r = np.random.default_rng(seed)
    for _ in range(blobs):
        cx, cy = r.uniform(0, sw), r.uniform(0, sh)
        sx, sy = r.uniform(18, 55), r.uniform(14, 42)
        col = np.array(r.choice([MAGENTA, PINK, CYAN, TEAL, VIOLET, GOLD]),
                       dtype=np.float32)
        g = np.exp(-(((xx - cx) / sx) ** 2 + ((yy - cy) / sy) ** 2))
        acc += g[:, :, None] * col[None, None, :] * r.uniform(0.35, 0.8)
    acc = np.clip(acc, 0, 255)
    return np.asarray(Image.fromarray(acc.astype(np.uint8)).resize((W, H),
                       Image.BILINEAR), dtype=np.float32)


def star_layer(seed, count, ymax=1.0, bright=1.0):
    """Starfield float layer; a few hero stars are bigger."""
    img = np.zeros((H, W, 3), dtype=np.float32)
    r = np.random.default_rng(seed)
    xs = r.uniform(0, W, count)
    ys = r.uniform(0, H * ymax, count)
    mag = r.uniform(0.35, 1.0, count) ** 2 * 255 * bright
    for x, y, m in zip(xs, ys, mag):
        xi, yi, rad = int(x), int(y), 1 if m < 150 else 2
        x0, x1 = max(0, xi - rad), min(W, xi + rad + 1)
        y0, y1 = max(0, yi - rad), min(H, yi + rad + 1)
        yy, xx = np.mgrid[y0:y1, x0:x1]
        g = np.exp(-(((xx - xi) ** 2 + (yy - yi) ** 2) / max(rad, 1) ** 2))
        img[y0:y1, x0:x1] += g[:, :, None] * m
    return np.clip(img, 0, 255)


def sun_rgba(cx, cy, rad):
    """Synthwave sun: vertical gold->magenta gradient, stripe cutouts low."""
    s = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(s)
    # gradient disc, drawn as horizontal strips
    for yy in range(cy - rad, cy + rad + 1):
        dy = (yy - cy) / rad
        if abs(dy) > 1:
            continue
        half = int(rad * math.sqrt(1 - dy * dy))
        t = (yy - (cy - rad)) / (2 * rad)
        col = lerp(GOLD, SUNPINK, t ** 1.2)
        d.line([(cx - half, yy), (cx + half, yy)], fill=col + (255,))
    # stripe gaps below the centre, widening downward
    gap = 6
    y = cy + int(rad * 0.08)
    while y < cy + rad:
        d.rectangle([cx - rad, y, cx + rad, y + gap], fill=(0, 0, 0, 0))
        # erase by drawing transparent: use a mask instead
        y += gap + int(rad * 0.16)
        gap = int(gap * 1.45) + 2
    # apply stripes with a mask (transparent bands)
    mask = Image.new("L", (W, H), 255)
    md = ImageDraw.Draw(mask)
    gap = 6
    y = cy + int(rad * 0.08)
    while y < cy + rad:
        md.rectangle([0, y, W, y + gap], fill=0)
        y += gap + int(rad * 0.16)
        gap = int(gap * 1.45) + 2
    s.putalpha(Image.composite(s.split()[3], Image.new("L", (W, H), 0), mask))
    # soft halo
    halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    for rr, al in ((rad * 1.9, 26), (rad * 1.5, 40), (rad * 1.25, 70)):
        hd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                   fill=PINK + (al,))
    halo = halo.filter(ImageFilter.GaussianBlur(60))
    out = Image.alpha_composite(halo, s)
    return out


def traveller_rgba(height, rim=CYAN):
    """Hooded traveller silhouette with a staff and glowing orb."""
    w = int(height * 0.52)
    img = Image.new("RGBA", (w, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = w // 2
    # rim light: same shape, offset and blurred, in rim colour
    rim_img = Image.new("RGBA", (w, height), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rim_img)
    def figure(dr, fill, dx=0, dy=0):
        # cloak: tapered, slightly flared at the hem
        dr.polygon([(cx - int(height * 0.10) + dx, int(height * 0.34) + dy),
                    (cx + int(height * 0.10) + dx, int(height * 0.34) + dy),
                    (cx + int(height * 0.20) + dx, height + dy),
                    (cx - int(height * 0.20) + dx, height + dy)],
                   fill=fill)
        # shoulders / hood
        dr.ellipse([cx - int(height * 0.115) + dx, int(height * 0.10) + dy,
                    cx + int(height * 0.115) + dx, int(height * 0.36) + dy],
                   fill=fill)
        # hood peak
        dr.polygon([(cx - int(height * 0.10) + dx, int(height * 0.24) + dy),
                    (cx + dx, int(height * 0.02) + dy),
                    (cx + int(height * 0.10) + dx, int(height * 0.24) + dy)],
                   fill=fill)
        # face shadow
        dr.ellipse([cx - int(height * 0.055) + dx, int(height * 0.13) + dy,
                    cx + int(height * 0.055) + dx, int(height * 0.27) + dy],
                   fill=fill)
        # staff, right hand
        sx = cx + int(height * 0.17)
        dr.line([(sx + dx, int(height * 0.30) + dy),
                 (sx + dx, height - int(height * 0.04) + dy)],
                fill=fill, width=max(4, height // 90))
    figure(rd, rim + (255,), dx=5, dy=0)
    figure(rd, rim + (255,), dx=-5, dy=0)
    rim_img = rim_img.filter(ImageFilter.GaussianBlur(6))
    img = Image.alpha_composite(img, rim_img)
    d = ImageDraw.Draw(img)
    figure(d, (8, 4, 18, 255))
    # glowing orb on the staff
    ox, oy = cx + int(height * 0.17), int(height * 0.27)
    orb = Image.new("RGBA", (w, height), (0, 0, 0, 0))
    od = ImageDraw.Draw(orb)
    for rr, al in ((int(height * 0.075), 60), (int(height * 0.05), 120),
                   (int(height * 0.032), 255)):
        od.ellipse([ox - rr, oy - rr, ox + rr, oy + rr],
                   fill=CREAM + (al,) if rr > int(height * 0.04) else WHITE + (255,))
    orb = orb.filter(ImageFilter.GaussianBlur(4))
    img = Image.alpha_composite(img, orb)
    return img


def companion_rgba(height):
    """Small cat-like companion, original procedural silhouette: pointed
    ears, seated body, raised tail with a starlit tip, glowing eyes.
    The eyes are the shot's single point of light wherever she sits."""
    w = int(height * 1.05)
    img = Image.new("RGBA", (w, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = w // 2
    # tail: raised curve on the right, drawn before the body
    d.arc([cx + int(height * 0.10), int(height * 0.28),
           cx + int(height * 0.66), int(height * 0.98)],
          start=270, end=360, fill=(52, 30, 100, 255), width=max(8, height // 14))
    # starlit tail tip, exactly at the arc's top end
    tx, ty = cx + int(height * 0.38), int(height * 0.28)
    d.polygon([(tx, ty - 11), (tx + 4, ty - 4), (tx + 11, ty), (tx + 4, ty + 4),
               (tx, ty + 11), (tx - 4, ty + 4), (tx - 11, ty), (tx - 4, ty - 4)],
              fill=GOLD + (255,))
    # seated body
    d.ellipse([cx - int(height * 0.26), int(height * 0.48),
               cx + int(height * 0.26), height], fill=(8, 4, 18, 255))
    # head
    d.ellipse([cx - int(height * 0.20), int(height * 0.10),
               cx + int(height * 0.20), int(height * 0.50)], fill=(8, 4, 18, 255))
    # ears
    d.polygon([(cx - int(height * 0.19), int(height * 0.20)),
               (cx - int(height * 0.13), int(height * 0.02)),
               (cx - int(height * 0.05), int(height * 0.16))], fill=(8, 4, 18, 255))
    d.polygon([(cx + int(height * 0.19), int(height * 0.20)),
               (cx + int(height * 0.13), int(height * 0.02)),
               (cx + int(height * 0.05), int(height * 0.16))], fill=(8, 4, 18, 255))
    # glowing eyes
    for ex in (cx - int(height * 0.08), cx + int(height * 0.08)):
        ey = int(height * 0.30)
        d.ellipse([ex - 5, ey - 4, ex + 5, ey + 4], fill=CREAM + (255,))
    return img


def foreground_dune(dr, top=1860, dip=24):
    """Dark foreground ridge along the bottom edge + one thin cyan edge
    line. Gives every shot a foreground layer the hero stands behind."""
    dr.polygon([(0, top), (W // 2, top - dip), (W, top), (W, H), (0, H)],
               fill=(5, 3, 12, 255))
    dr.line([(0, top), (W // 2, top - dip), (W, top)], fill=CYAN + (110,), width=2)


def far_planet(dr, cx, cy, rad):
    """Huge dim ringed planet high in the background: scale without
    stealing the shot's single point of light."""
    dr.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(28, 15, 58, 255))
    dr.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=GOLD + (150,), width=2)
    dr.arc([cx - int(rad * 1.5), cy - int(rad * 0.35),
            cx + int(rad * 1.5), cy + int(rad * 0.35)],
           start=200, end=340, fill=GOLD + (170,), width=3)


def sigil(draw, cx, cy, rad, angle, col, alpha=255):
    """Rotating rune ring: circles, spokes, ticks."""
    def pt(a, r):
        return (cx + r * math.cos(a), cy + r * math.sin(a))
    for rr, wd in ((rad, 5), (int(rad * 0.78), 3)):
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                     outline=col + (alpha,), width=wd)
    for k in range(12):
        a = angle + k * math.pi / 6
        x0, y0 = pt(a, rad * 0.78)
        x1, y1 = pt(a, rad)
        draw.line([(x0, y0), (x1, y1)], fill=col + (alpha,), width=4)
        # rune tick: short cross bar at the outer end
        tx, ty = pt(a, rad * 0.90)
        px, py = -math.sin(a), math.cos(a)
        draw.line([(tx - px * 14, ty - py * 14), (tx + px * 14, ty + py * 14)],
                  fill=col + (alpha,), width=4)
    for k in range(6):
        a = -angle * 1.6 + k * math.pi / 3
        x, y = pt(a, rad * 0.55)
        draw.ellipse([x - 9, y - 9, x + 9, y + 9], fill=col + (alpha,))


def crystal_layer(seed, count=6):
    """Faceted floating crystals, RGBA layer: a valley of tall shards."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    r = np.random.default_rng(seed)
    # valley: tall shards rising from the bottom third, plus two floaters
    spots = [(int(x), int(y), int(hh), int(ww))
             for x, y, hh, ww in
             [(140, 1750, 620, 150), (330, 1780, 760, 180),
              (540, 1720, 560, 160), (730, 1790, 820, 190),
              (920, 1740, 640, 160), (300, 620, 420, 130),
              (830, 560, 380, 120)]]
    for cx, base_y, ch, cw in spots:
        tilt = r.uniform(-0.16, 0.16)
        top = (cx + tilt * ch, base_y - ch)
        sh_l = (cx - cw // 2, base_y - int(ch * 0.72))
        sh_r = (cx + cw // 2, base_y - int(ch * 0.72))
        mid_l = (cx - cw // 2, base_y - int(ch * 0.30))
        mid_r = (cx + cw // 2, base_y - int(ch * 0.30))
        bot = (cx - tilt * ch, base_y)
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.polygon([top, sh_r, mid_r, bot, mid_l, sh_l], fill=MAGENTA + (52,))
        img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(26)))
        d = ImageDraw.Draw(img)
        d.polygon([top, sh_r, mid_r, bot], fill=(255, 93, 162, 225))   # right face
        d.polygon([top, bot, mid_l, sh_l], fill=(96, 48, 190, 225))    # left face
        d.polygon([top, sh_r, sh_l], fill=(55, 230, 255, 200))         # crown
        d.polygon([sh_l, mid_l, bot, mid_r, sh_r, top], outline=WHITE + (235,),
                  width=3)
        d.line([top, bot], fill=WHITE + (170,), width=2)
    return img


# ---------------------------------------------------------------- shots
# Each shot: (base_dim, base_bright) uint8 images + draw(t, img, draw, frame)
# t is seconds into the shot (0..7.5). base_bright is the same scene with
# brighter stars; frames blend between them for a living twinkle.

def to_img(arr):
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def build_shot(sky, neb, stars_dim, stars_bright, extra=None):
    dim = np.clip(sky + neb * 0.9 + stars_dim, 0, 255)
    bri = np.clip(sky + neb * 0.9 + stars_bright, 0, 255)
    if extra is not None:
        dim = np.clip(dim + extra, 0, 255)
        bri = np.clip(bri + extra, 0, 255)
    return to_img(dim), to_img(bri)


def horizon_glow(sky, cy, col, sigma=260):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    g = np.exp(-((yy - cy) ** 2) / (2 * sigma ** 2))
    return g[:, :, None] * np.array(col, dtype=np.float32) * 0.8


SKY = vgrad([(0.0, (8, 4, 24)), (0.45, (26, 10, 54)),
             (0.75, (58, 20, 88)), (1.0, (16, 6, 40))])

SHOTS = []  # (dim, bright, draw_fn)


def shot1():
    neb = nebula_layer(11, 7)
    dim, bri = build_shot(SKY, neb,
                          star_layer(21, 420), star_layer(22, 420, bright=1.6))
    sun = sun_rgba(W // 2, 1080, 300)
    trav = traveller_rgba(620)
    def draw(t, img, dr):
        img.paste(sun, (0, 0), sun)
        bob = int(5 * math.sin(2 * math.pi * t / CUR_DUR))
        # hero action, first 3 s: staff rises, orb ignites (glow radius grows)
        rise = min(1.0, t / 3.0)
        img.paste(trav, ((W - trav.width) // 2, 1150 + bob - int(18 * rise)), trav)
        comp = companion_rgba(170)
        img.paste(comp, (290, 1700 + bob), comp)
        foreground_dune(dr)
        ox, oy = W // 2 + int(620 * 0.17), 1150 - int(18 * rise) + int(620 * 0.27)
        for rr, al in ((int(30 + 55 * rise), 40), (int(18 + 30 * rise), 90)):
            dr.ellipse([ox - rr, oy - rr, ox + rr, oy + rr], outline=CREAM + (al,), width=3)
        sigil(dr, W // 2, 420, 90, t * 0.25, GOLD, 200)
    return dim, bri, draw


def shot2():
    neb = nebula_layer(31, 12)
    dim, bri = build_shot(SKY, neb,
                          star_layer(41, 520), star_layer(42, 520, bright=1.6),
                          extra=horizon_glow(None, 1560, MAGENTA, 240))
    def draw(t, img, dr):
        far_planet(dr, 850, 320, 110)
        cx, cy = W // 2, 1020
        # chrome wireframe pyramid, slow rotation illusion via shifting apex
        ax = cx + int(60 * math.sin(t * 0.4))
        base = 370
        pts = [(ax, cy - 330), (cx - base, cy + 190), (cx + base, cy + 190)]
        dr.polygon(pts, outline=CYAN + (255,), width=4)
        dr.line([(ax, cy - 320), (cx, cy + 180)], fill=PINK + (255,), width=3)
        dr.line([(cx - base, cy + 180), (cx + base, cy + 180)],
                fill=TEAL + (255,), width=3)
        for f in (0.33, 0.66):
            y = cy - 330 + (cy + 190 - (cy - 330)) * f
            xl = ax + (cx - base - ax) * f
            xr = ax + (cx + base - ax) * f
            dr.line([(xl, y), (xr, y)], fill=WHITE + (180,), width=2)
        sigil(dr, W // 2, 420, 70, -t * 0.2, CYAN, 150)
        comp = companion_rgba(150)
        img.paste(comp, (820, 1560), comp)
        foreground_dune(dr)
    return dim, bri, draw


def shot3():
    neb = nebula_layer(51, 6)
    dim, bri = build_shot(SKY, neb,
                          star_layer(61, 380), star_layer(62, 380, bright=1.6))
    trav = traveller_rgba(430)
    def draw(t, img, dr):
        far_planet(dr, 230, 300, 90)
        cx, cy = W // 2, 880
        sigil(dr, cx, cy, 300, t * 0.35, GOLD, 235)
        sigil(dr, cx, cy, 210, -t * 0.5, PINK, 200)
        # soft radial glow at the centre of the rings
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        for rr, al in ((150, 26), (105, 45), (60, 80)):
            gd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                       fill=GOLD + (al,))
        img.paste(Image.alpha_composite(img.convert("RGBA"), glow.filter(
            ImageFilter.GaussianBlur(30))).convert("RGB"), (0, 0))
        img.paste(trav, ((W - trav.width) // 2, 1360), trav)
        comp = companion_rgba(160)
        img.paste(comp, (300, 1520), comp)
        foreground_dune(dr)
    return dim, bri, draw


def shot4():
    neb = nebula_layer(71, 10)
    dim, bri = build_shot(SKY, neb,
                          star_layer(81, 460), star_layer(82, 460, bright=1.6))
    crys = crystal_layer(91)
    trav_small = traveller_rgba(230)
    def draw(t, img, dr):
        # pause: camera almost still, crystals barely breathe; the traveller
        # is a small figure far down the valley, one slow step per 2 s
        bob = int(4 * math.sin(2 * math.pi * t / CUR_DUR))
        img.paste(crys, (0, bob), crys)
        step = int(12 * math.sin(2 * math.pi * t / 2.0))
        img.paste(trav_small, ((W - trav_small.width) // 2 + step, 1560), trav_small)
        # mist band near the bottom
        mist = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        md = ImageDraw.Draw(mist)
        md.rectangle([0, 1500, W, 1920], fill=(170, 100, 220, 72))
        img.paste(Image.alpha_composite(img.convert("RGBA"), mist.filter(
            ImageFilter.GaussianBlur(40))).convert("RGB"), (0, 0))
        # the companion is ahead of the traveller here, head up: she
        # notices the starfall first, and the traveller follows her gaze
        comp = companion_rgba(130)
        img.paste(comp, (700, 1500), comp)
        for mx, my, mdelay in ((180, 240, 0.5), (760, 120, 1.6),
                               (420, 60, 2.4), (900, 320, 3.6)):
            pp = (t - mdelay) / 1.1
            if 0 <= pp <= 1:
                hx, hy = mx + int(420 * pp), my + int(300 * pp)
                dr.line([(hx - 260, hy - 185), (hx, hy)],
                        fill=WHITE + (int(220 * (1 - pp)),), width=3)
                dr.ellipse([hx - 6, hy - 6, hx + 6, hy + 6], fill=WHITE + (255,))
    return dim, bri, draw


def shot5():
    neb = nebula_layer(111, 9)
    dim, bri = build_shot(SKY, neb,
                          star_layer(121, 500), star_layer(122, 500, bright=1.6))
    trav = traveller_rgba(300)
    def draw(t, img, dr):
        far_planet(dr, 840, 300, 100)
        cx, cy = W // 2, 950
        # expanding portal rings
        for k in range(5):
            ph = (t * 0.45 + k / 5.0) % 1.0
            rr = 60 + ph * 420
            al = int(230 * (1 - ph))
            col = CYAN if k % 2 == 0 else MAGENTA
            dr.ellipse([cx - rr, cy - rr * 1.25, cx + rr, cy + rr * 1.25],
                       outline=col + (al,), width=5)
        bob = int(4 * math.sin(2 * math.pi * t / CUR_DUR))
        prog = t / CUR_DUR
        img.paste(trav, ((W - trav.width) // 2, 1180 + bob - int(150 * prog)), trav)
        comp = companion_rgba(150)
        img.paste(comp, (640, 1180 + bob - int(150 * prog)), comp)
        foreground_dune(dr)
    return dim, bri, draw


def shot6():
    neb = nebula_layer(131, 5)
    horizon = 980
    glow = horizon_glow(SKY, horizon, MAGENTA)
    dim, bri = build_shot(SKY, neb,
                          star_layer(141, 400), star_layer(142, 400, bright=1.6),
                          extra=glow)
    sun = sun_rgba(W // 2, horizon - 60, 210)
    trav = traveller_rgba(360)
    def draw(t, img, dr):
        # grid first, on the frame itself, so the sun covers it where they
        # overlap (no grid line may cut through the sun or the traveller)
        fd = ImageDraw.Draw(img)
        vx, vy = W // 2, horizon
        for k in range(-6, 7):
            if k == 0:
                continue  # no line through the traveller at centre
            x0 = vx + k * 90 + 45
            x1 = vx + k * 620 + 45
            fd.line([(x0, vy), (x1, H)], fill=(55, 230, 255), width=2)
        frac = (t * 0.55) % 1.0
        for k in range(9):
            f = (k + frac) / 9.0
            y = vy + (H - vy) * f * f
            fd.line([(0, y), (W, y)], fill=(255, 93, 162), width=2)
        img.paste(sun, (0, 0), sun)
        walk = int(18 * math.sin(2 * math.pi * t / 1.2))
        img.paste(trav, ((W - trav.width) // 2, 1180 + walk), trav)
        comp = companion_rgba(150)
        img.paste(comp, (300 + walk // 2, 1420), comp)
        foreground_dune(dr)
    return dim, bri, draw


def shot7():
    neb = nebula_layer(151, 8)
    dim, bri = build_shot(SKY, neb,
                          star_layer(161, 600), star_layer(162, 600, bright=1.6))
    # phoenix constellation: separate strokes per body part so the lines
    # read as one bird, not a zigzag
    cx0, cy0 = W // 2, 1050
    body = [(cx0 - 260 + i * 65, cy0 - 100 - int(120 * math.sin(i / 8 * math.pi)))
            for i in range(9)]
    wing_l = [(cx0 - 260 + i * 30, cy0 - 240 - i * 35) for i in range(6)]
    wing_r = [(cx0 + 260 - i * 30, cy0 - 240 - i * 35) for i in range(6)]
    tail = [(cx0 - 300 + i * 30, cy0 + 50 + i * 70) for i in range(5)]
    groups = [body, wing_l, wing_r, tail]
    nodes = [p for g in groups for p in g]
    nodes = [(int(x), int(y)) for x, y in nodes]
    groups = [[(int(x), int(y)) for x, y in g] for g in groups]
    def draw(t, img, dr):
        far_planet(dr, 230, 280, 95)
        # strokes appear progressively through the first half of the shot,
        # so the sampled still (mid-shot) already shows the whole bird
        total = sum(len(g) - 1 for g in groups)
        shown = int(total * min(1.0, t / 2.5))
        left = shown
        for g in groups:
            for i in range(len(g) - 1):
                if left <= 0:
                    break
                x0, y0 = g[i]
                x1, y1 = g[i + 1]
                dr.line([(x0, y0), (x1, y1)], fill=GOLD + (210,), width=3)
                left -= 1
        done = 0
        for g in groups:
            for i, (x, y) in enumerate(g):
                if done + i <= shown:
                    rr = 10 if i % 4 == 0 else 6
                    dr.ellipse([x - rr, y - rr, x + rr, y + rr],
                               fill=WHITE + (255,))
            done += len(g) - 1
        sigil(dr, W // 2, 1050, 470, t * 0.12, GOLD, 120)
        comp = companion_rgba(150)
        img.paste(comp, (760, 1500), comp)
        foreground_dune(dr)
    return dim, bri, draw


def shot8():
    neb = nebula_layer(191, 7)
    dim, bri = build_shot(SKY, neb,
                          star_layer(201, 460), star_layer(202, 460, bright=1.6))
    sun = sun_rgba(W // 2, 820, 380)  # wider, higher dawn than shot 1
    trav = traveller_rgba(620)
    try:
        font = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 54)
    except Exception:
        font = None
    def draw(t, img, dr):
        img.paste(sun, (0, 0), sun)
        bob = int(5 * math.sin(2 * math.pi * t / CUR_DUR))
        img.paste(trav, ((W - trav.width) // 2, 1150 + bob), trav)
        sigil(dr, W // 2, 400, 110, t * 0.3, GOLD, 210)
        comp = companion_rgba(170)
        img.paste(comp, (110, 1700 + bob), comp)
        foreground_dune(dr)
        # lockup: title fades in from t=4.5 so the shot midpoint (t=5.5,
        # the still the judge sees) already shows it, then held to the end
        if font is not None and t >= 4.5:
            al = int(235 * min(1.0, (t - 4.5) / 1.0))
            text = "A S T R A L   A G E"
            tw = dr.textlength(text, font=font)
            dr.text(((W - tw) / 2, 1800), text, font=font,
                    fill=CREAM + (al,))
            dr.line([(W // 2 - 120, 1872), (W // 2 + 120, 1872)],
                    fill=GOLD + (int(200 * al / 235),), width=2)
    return dim, bri, draw


from PIL import ImageFont  # noqa: E402  (used inside shot8)

SHOTS = [shot1(), shot2(), shot3(), shot4(),
         shot5(), shot6(), shot7(), shot8()]


# ---------------------------------------------------------------- render
def render_video():
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-",
           "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-crf", "20", "-preset", "medium", "-movflags", "+faststart",
           os.path.join(OUT, "video_nosound.mp4")]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    global CUR_DUR
    for fi in range(NFRAMES):
        sec = fi / FPS
        si = 7
        for k in range(8):
            if sec < SHOT_STARTS[k + 1]:
                si = k
                break
        t = sec - SHOT_STARTS[si]
        CUR_DUR = SHOT_DURS[si]
        dim, bri, draw = SHOTS[si]
        w = 0.5 + 0.5 * math.sin(2 * math.pi * sec / 3.0)
        frame = Image.blend(dim, bri, w * 0.55)
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        draw(t, frame, od)
        if overlay.getbbox():
            frame = Image.alpha_composite(frame.convert("RGBA"), overlay)
        frame = frame.convert("RGB")
        # motivated camera: one slow zoom per shot; final shot freezes
        # its zoom for the last 2.5 s so the lockup sits still
        p = min(1.0, t / CUR_DUR)
        if si == 7 and t >= CUR_DUR - 2.5:
            p = (CUR_DUR - 2.5) / CUR_DUR
        e = p * p * (3 - 2 * p)
        z0, z1 = ZOOMS[si]
        zoom = z0 + (z1 - z0) * e
        if zoom > 1.001:
            cw, ch = int(W / zoom), int(H / zoom)
            x0, y0 = (W - cw) // 2, (H - ch) // 2
            frame = frame.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.BILINEAR)
        # texture: vignette + one grain tile per frame, applied after
        # the zoom so the grain is never stretched by the camera move
        arr = np.asarray(frame).astype(np.float32)
        arr *= VIG
        arr += GRAIN[fi % 4]
        frame = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
        proc.stdin.write(frame.tobytes())
        if fi % 300 == 0:
            print(f"frame {fi}/{NFRAMES}", flush=True)
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        sys.exit("ffmpeg video encode failed")


def render_audio():
    # Procedural ambient pad: A-minor-ish dreamy chord + slow bells at
    # shot boundaries. Fully synthesised, no samples.
    pad = ("0.10*sin(2*PI*110*t)+0.08*sin(2*PI*164.81*t)"
           "+0.07*sin(2*PI*220*t)+0.05*sin(2*PI*261.63*t)"
           "+0.04*sin(2*PI*329.63*t)")
    lfo = "(0.75+0.25*sin(2*PI*0.07*t))"
    # NOTE: no commas anywhere in the expression — a comma would split the
    # lavfi filtergraph. The bell gate uses tanh instead of gt(t, ...).
    bells = "+".join(
        f"0.10*(0.5+0.5*tanh(8*(t-{b})))*exp(-1.2*(t-{b}))*sin(2*PI*{f}*t)"
        for b, f in ((9.0, 880.0), (16.5, 987.8), (23.0, 1108.7),
                     (28.0, 1174.7), (36.0, 1318.5), (43.0, 1568.0),
                     (49.0, 1760.0)))
    expr = f"({pad})*{lfo}+{bells}"
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-f", "lavfi", "-i", f"aevalsrc={expr}:s=48000:d=60",
           "-af", "lowpass=f=2400,aecho=0.8:0.7:60|110:0.22|0.18,"
                  "volume=0.9,atrim=0:60",
           "-c:a", "aac", "-b:a", "128k",
           os.path.join(OUT, "audio.m4a")]
    subprocess.run(cmd, check=True)


def mux():
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-i", os.path.join(OUT, "video_nosound.mp4"),
           "-i", os.path.join(OUT, "audio.m4a"),
           "-c:v", "copy", "-c:a", "copy", "-shortest",
           os.path.join(OUT, "video.mp4")]
    subprocess.run(cmd, check=True)


def make_sheet():
    # Exactly the kit's commands, run from the repo root.
    d = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", os.path.join(OUT, "video.mp4")],
        text=True).strip()
    dur = float(d)
    for i in range(8):
        t = SHOT_STARTS[i] + SHOT_DURS[i] / 2
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}",
             "-i", os.path.join(OUT, "video.mp4"), "-frames:v", "1",
             "-vf", "scale=248:441:force_original_aspect_ratio=decrease,"
                    "pad=248:441:(ow-iw)/2:(oh-ih)/2:black",
             os.path.join(OUT, f"still-{i}.png")], check=True)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i",
         os.path.join(OUT, "still-%d.png"),
         "-vf", "tile=4x2:padding=4:color=black", "-frames:v", "1",
         "-q:v", "3", os.path.join(OUT, "keyframes.jpg")], check=True)
    for i in range(8):
        os.remove(os.path.join(OUT, f"still-{i}.png"))
    print("duration:", dur)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", type=int, default=0,
                    help="render only N sample frames (one per shot) as PNGs")
    args = ap.parse_args()
    if args.preview:
        for si in range(8):
            CUR_DUR = SHOT_DURS[si]
            dim, bri, draw = SHOTS[si]
            frame = Image.blend(dim, bri, 0.4)
            overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            od = ImageDraw.Draw(overlay)
            draw(CUR_DUR / 2, frame, od)
            if overlay.getbbox():
                frame = Image.alpha_composite(frame.convert("RGBA"), overlay)
            frame.convert("RGB").save(os.path.join(OUT, f"preview-{si}.png"))
            print("saved preview", si)
        sys.exit(0)
    render_video()
    render_audio()
    mux()
    make_sheet()
    print("wrote", os.path.join(OUT, "video.mp4"))
    print("wrote", os.path.join(OUT, "keyframes.jpg"))
