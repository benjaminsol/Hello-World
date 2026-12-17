"""Animated explainer graphics for the psoas self-release script.

  python -m scriptbot.motion.psoas OUT_DIR [--script path/to/script.json]

Writes 01_hook.mp4 ... 08_safety.mp4, one per shot, sized for vertical video, with the
top and bottom of the frame left clear for on-screen text and app buttons. Feed the
folder to `python -m scriptbot video ... --clips OUT_DIR`. Each clip animates, then holds,
and is longer than needed so it can be trimmed to your voiceover. Swap any shot for your
own footage by replacing its file (keep the number prefix).
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
BG_TOP, BG_BOT = (14, 38, 44), (24, 62, 66)
BONE, BONE_EDGE = (236, 226, 208), (196, 182, 158)
MUSCLE, MUSCLE_HI = (214, 72, 72), (255, 120, 110)
INK, ACCENT, SOFT = (245, 245, 240), (255, 205, 90), (150, 190, 190)
FONT_PATHS = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def font(size):
    for p in FONT_PATHS:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def ease(t):  # 0..1 -> smooth 0..1
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def seg(t, a, b):
    return ease((t - a) / (b - a)) if b > a else float(t >= a)


_BG = None


def background():
    global _BG
    if _BG is None:
        img = Image.new("RGB", (W, H))
        d = ImageDraw.Draw(img)
        for y in range(H):
            k = y / H
            d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * k) for a, b in zip(BG_TOP, BG_BOT)))
        _BG = img
    return _BG.copy()


def label(d, text, xy, anchor="lm", size=40, fill=INK, alpha=1.0):
    if alpha <= 0:
        return
    f = font(size)
    col = tuple(int(c * alpha + bg * (1 - alpha)) for c, bg in zip(fill, BG_BOT))
    d.text(xy, text, font=f, fill=col, anchor=anchor)


def leader(d, a, b, alpha):
    if alpha > 0:
        col = tuple(int(c * alpha + bg * (1 - alpha)) for c, bg in zip(SOFT, BG_BOT))
        d.line([a, b], fill=col, width=4)
        d.ellipse([a[0] - 7, a[1] - 7, a[0] + 7, a[1] + 7], fill=col)


# ---------- front-view skeleton with psoas ----------

def psoas_outline(side=-1, sx=1.0, ox=540, oy=0):
    """Tapered band from lumbar spine to the lesser trochanter. side -1 = viewer's left."""
    centre = [(70, 610), (85, 740), (92, 880), (100, 1000), (118, 1100), (128, 1185)]
    width = [26, 44, 54, 50, 34, 16]
    left, right = [], []
    for (dx, y), w in zip(centre, width):
        x = ox + side * dx * sx
        left.append((x - w / 2, y + oy))
        right.append((x + w / 2, y + oy))
    return left + right[::-1]


def draw_skeleton(d, oy=0):
    # lumbar vertebrae T12-L5
    for i in range(6):
        y = 560 + i * 62 + oy
        d.rounded_rectangle([490, y, 590, y + 50], radius=14, fill=BONE, outline=BONE_EDGE, width=3)
        d.rectangle([450, y + 16, 490, y + 32], fill=BONE)
        d.rectangle([590, y + 16, 630, y + 32], fill=BONE)
    # sacrum
    d.polygon([(488, 935 + oy), (592, 935 + oy), (560, 1060 + oy), (520, 1060 + oy)], fill=BONE, outline=BONE_EDGE)
    # iliac wings (fan-shaped blades either side of the sacrum)
    wing = [(492, 900), (440, 845), (370, 835), (318, 870), (305, 930), (335, 995), (395, 1050), (455, 1060), (488, 1000)]
    for side in (-1, 1):
        pts = [(540 + side * (540 - x), y + oy) if side > 0 else (x, y + oy) for x, y in wing]
        d.polygon(pts, fill=BONE, outline=BONE_EDGE)
        cx = 540 + side * 140
        d.arc([cx - 60, 900 + oy, cx + 60, 1010 + oy], 200 if side < 0 else -20, 340 if side < 0 else 160, fill=BONE_EDGE, width=3)
    # pubic rami + symphysis
    d.line([(420, 1060 + oy), (520, 1120 + oy)], fill=BONE, width=26)
    d.line([(660, 1060 + oy), (560, 1120 + oy)], fill=BONE, width=26)
    d.rounded_rectangle([518, 1100 + oy, 562, 1140 + oy], radius=8, fill=BONE)
    # femurs
    for s in (-1, 1):
        hx = 540 + s * 170
        d.ellipse([hx - 38, 1062 + oy, hx + 38, 1138 + oy], fill=BONE, outline=BONE_EDGE, width=3)
        d.line([(hx, 1100 + oy), (hx + s * 50, 1140 + oy)], fill=BONE, width=36)
        d.line([(hx + s * 45, 1140 + oy), (hx + s * 20, 1560 + oy)], fill=BONE, width=44)
        d.ellipse([hx + s * 45 - 32, 1110 + oy, hx + s * 45 + 32, 1170 + oy], fill=BONE)  # greater trochanter
        lt = (540 + s * 128, 1185 + oy)
        d.ellipse([lt[0] - 14, lt[1] - 14, lt[0] + 14, lt[1] + 14], fill=BONE_EDGE)        # lesser trochanter


def draw_psoas(img, reveal=1.0, glow=0.0, short=1.0, oy=0):
    """reveal: 0..1 draws the muscle top-down. glow: 0..1 brightens it."""
    if reveal <= 0:
        return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    col = tuple(int(a + (b - a) * glow) for a, b in zip(MUSCLE, MUSCLE_HI))
    for side in (-1, 1):
        ld.polygon(psoas_outline(side, oy=oy), fill=col + (235,))
        # fibre lines
        pts = psoas_outline(side, oy=oy)
        n = len(pts) // 2
        for k in range(1, 4):
            line = [(pts[i][0] + (pts[-1 - i][0] - pts[i][0]) * k / 4, pts[i][1]) for i in range(n)]
            ld.line(line, fill=(255, 170, 160, 110), width=3)
    ymax = 560 + oy + (1200 - 560) * reveal
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rectangle([0, 0, W, ymax], fill=255)
    layer.putalpha(Image.composite(layer.getchannel("A"), Image.new("L", (W, H), 0), mask))
    if glow > 0:
        blur = layer.filter(ImageFilter.GaussianBlur(18))
        img.alpha_composite(blur)
    img.alpha_composite(layer)


def scene_anatomy(t, dur, mode):
    img = background().convert("RGBA")
    d = ImageDraw.Draw(img)
    oy = 30
    draw_skeleton(d, oy)
    if mode == "hook":
        draw_psoas(img, reveal=seg(t, 0.4, 2.6), glow=0.25 + 0.25 * math.sin(t * 3) if t > 2.6 else 0.0, oy=oy)
        d = ImageDraw.Draw(img)
        a = seg(t, 2.6, 3.2)
        label(d, "spine", (180, 700 + oy), size=46, alpha=a)
        label(d, "legs", (180, 1450 + oy), size=46, alpha=a)
        leader(d, (440, 720 + oy), (300, 700 + oy), a)
        leader(d, (375, 1420 + oy), (290, 1450 + oy), a)
    elif mode == "labels":
        draw_psoas(img, reveal=1, glow=0.2, oy=oy)
        d = ImageDraw.Draw(img)
        for i, (txt, anchor_pt, text_pt) in enumerate([
                ("lower spine", (632, 650 + oy), (760, 600 + oy)),
                ("pelvis", (440, 960 + oy), (240, 900 + oy)),
                ("medial femur", (668, 1185 + oy), (540, 1360 + oy))]):
            a = seg(t, 0.4 + i * 1.2, 1.0 + i * 1.2)
            if text_pt[0] == 540:   # centred between the femurs, leader to the top of the label
                leader(d, anchor_pt, (590, text_pt[1] - 26), a)
                label(d, txt, text_pt, anchor="mm", size=38, alpha=a)
                continue
            left = text_pt[0] < 540
            leader(d, anchor_pt, (text_pt[0] + (12 if left else -12), text_pt[1]), a)
            label(d, txt, text_pt, anchor="rm" if left else "lm", size=38, alpha=a)
        a = seg(t, 4.2, 4.8)
        label(d, "PSOAS", (540, 525), anchor="mm", size=74, fill=MUSCLE_HI, alpha=a)
    elif mode == "lock":
        pulse = 0.5 + 0.5 * math.sin(t * 4)
        draw_psoas(img, reveal=1, glow=0.3 + 0.5 * pulse * seg(t, 0.2, 1.0), oy=oy)
        d = ImageDraw.Draw(img)
        a = seg(t, 0.8, 1.5)
        for cx in (540 - 92, 540 + 92):  # lock icons on each psoas
            cy = 880 + oy
            if a > 0:
                d.arc([cx - 26, cy - 62, cx + 26, cy - 10], 180, 360, fill=ACCENT, width=10)
                d.rounded_rectangle([cx - 36, cy - 34, cx + 36, cy + 26], radius=10, fill=ACCENT)
                d.ellipse([cx - 7, cy - 14, cx + 7, cy], fill=BG_BOT)
        a2 = seg(t, 1.6, 2.2)
        label(d, "DEEP MUSCLE LOCK", (540, 525), anchor="mm", size=66, fill=ACCENT, alpha=a2)
    return img.convert("RGB")


# ---------- top-down: lying on your back, finding the spot ----------

SKIN, SKIN_EDGE, SHIRT = (226, 186, 160), (190, 150, 125), (70, 120, 130)


def draw_body_top(d):
    d.ellipse([470, 440, 610, 590], fill=SKIN, outline=SKIN_EDGE, width=3)          # head
    d.rounded_rectangle([520, 580, 560, 630], radius=10, fill=SKIN)                # neck
    d.rounded_rectangle([400, 620, 680, 1060], radius=90, fill=SHIRT)              # torso
    d.rounded_rectangle([410, 960, 670, 1170], radius=80, fill=(60, 80, 110))      # hips/shorts
    for s in (-1, 1):                                                              # arms at sides
        x = 540 + s * 175
        d.rounded_rectangle([x - 32, 650, x + 32, 1020], radius=30, fill=SKIN, outline=SKIN_EDGE, width=2)
    for s in (-1, 1):                                                              # bent knees seen from above (foreshortened thighs)
        x = 540 + s * 75
        d.rounded_rectangle([x - 62, 1120, x + 62, 1380], radius=60, fill=SKIN, outline=SKIN_EDGE, width=2)
        d.ellipse([x - 58, 1330, x + 58, 1430], fill=SKIN, outline=SKIN_EDGE, width=2)   # knee caps
    d.ellipse([532, 900, 548, 916], fill=(40, 60, 70))                              # navel marker


def scene_find(t, dur):
    img = background().convert("RGBA")
    d = ImageDraw.Draw(img)
    draw_body_top(d)
    asis, navel = (440, 1000), (540, 908)
    target = (asis[0] + (navel[0] - asis[0]) * 0.42, asis[1] + (navel[1] - asis[1]) * 0.42)
    # step 1: hip bone
    a1 = seg(t, 0.3, 0.9)
    if a1:
        r = 16 + 6 * math.sin(t * 5)
        d.ellipse([asis[0] - r, asis[1] - r, asis[0] + r, asis[1] + r], outline=ACCENT, width=6)
        leader(d, (asis[0] - 22, asis[1] + 10), (230, 1215), a1)
        label(d, "front hip bone", (50, 1250), size=38, fill=ACCENT, alpha=a1)
    # step 2: two inches in toward the navel
    a2 = seg(t, 2.2, 3.4)
    if a2:
        end = (asis[0] + (target[0] - asis[0]) * a2, asis[1] + (target[1] - asis[1]) * a2)
        d.line([asis, end], fill=INK, width=8)
        if a2 > 0.95:
            ang = math.atan2(target[1] - asis[1], target[0] - asis[0])
            for da in (2.6, -2.6):
                d.line([end, (end[0] + 28 * math.cos(ang + da), end[1] + 28 * math.sin(ang + da))], fill=INK, width=8)
        label(d, "2 inches in", (775, 780), size=44, alpha=seg(t, 2.8, 3.4))
        leader(d, (target[0] + 20, target[1] - 10), (765, 790), seg(t, 2.8, 3.4))
    # step 3: fingertips sink on the exhale
    a3 = seg(t, 4.4, 5.0)
    if a3:
        sink = seg(t, 5.0, 7.5)
        for i, dx in enumerate((-30, 0, 30)):
            cx, cy = target[0] + dx, target[1] + 30 - i % 2 * 10
            rr = 22 - 6 * sink
            shade = int(60 + 120 * sink)
            d.ellipse([cx - rr - 6, cy - rr - 6, cx + rr + 6, cy + rr + 6], fill=(shade // 3, shade // 4, shade // 4))
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=SKIN, outline=SKIN_EDGE, width=3)
        breath = "exhale..." if math.sin(t * 1.2) < 0 else "sink slowly"
        label(d, breath, (800, 1180), anchor="mm", size=46, fill=ACCENT, alpha=a3)
    # nudge the figure down so a 3-line caption above it never covers the head
    out = background()
    out.paste(img.convert("RGB").crop((0, 0, W, H - 110)), (0, 110))
    return out


# ---------- side view: leg raise check ----------

def scene_raise(t, dur):
    img = background().convert("RGBA")
    d = ImageDraw.Draw(img)
    floor = 1330
    d.rectangle([60, floor, 1020, floor + 14], fill=(40, 80, 84))
    d.text((540, 470), "", font=font(10))
    lift = 0.5 - 0.5 * math.cos(max(0.0, t - 1.2) * 1.6) if t > 1.2 else 0.0   # foot lifts and lowers
    hip, = [(560, 1210)]
    # torso and head lying flat
    d.ellipse([90, 1150, 230, 1290], fill=SKIN, outline=SKIN_EDGE, width=3)
    d.rounded_rectangle([210, 1170, 600, 1320], radius=70, fill=SHIRT)
    # resting leg (far side) bent, foot on floor
    knee_r, foot_r = (740, 1030), (880, floor - 20)
    d.line([hip, knee_r, foot_r], fill=SKIN_EDGE, width=60, joint="curve")
    # active leg: foot rises a little, knee hinges
    knee = (740 - 10 * lift, 1030 - 60 * lift)
    foot = (880 - 10 * lift, floor - 20 - 90 * lift)
    d.line([hip, knee, foot], fill=SKIN, width=66, joint="curve")
    d.ellipse([knee[0] - 34, knee[1] - 34, knee[0] + 34, knee[1] + 34], fill=SKIN)
    d.ellipse([foot[0] - 20, foot[1] - 30, foot[0] + 70, foot[1] + 20], fill=SKIN)
    # psoas inside the body: lumbar spine to inner thigh, brightens as it contracts
    glow = lift
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    col = tuple(int(a + (b - a) * glow) for a, b in zip(MUSCLE, MUSCLE_HI))
    thick = 26 + 14 * glow
    ld.line([(400, 1265), (500, 1250), (600, 1215 - 20 * lift)], fill=col + (230,), width=int(thick), joint="curve")
    if glow > 0.05:
        img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(14)))
    img.alpha_composite(layer)
    d = ImageDraw.Draw(img)
    # hand on the front of the hip
    hx, hy = 520, 1160
    d.rounded_rectangle([hx - 60, hy - 34, hx + 70, hy + 20], radius=24, fill=SKIN, outline=SKIN_EDGE, width=3)
    label(d, "raise slightly", (880, 860), anchor="mm", size=44, alpha=seg(t, 1.0, 1.6))
    d.line([(880, 900), (880, 960)], fill=INK, width=6)
    d.polygon([(865, 920), (895, 920), (880, 895)], fill=INK)
    a = min(1.0, glow * 1.6)
    label(d, "feel it contract", (430, 1430), anchor="mm", size=48, fill=MUSCLE_HI, alpha=a)
    return img.convert("RGB")


# ---------- breathing hold ----------

def scene_breathe(t, dur):
    img = background()
    d = ImageDraw.Draw(img)
    cycle = 9.0
    ph = (t % cycle) / cycle
    k = 0.5 - 0.5 * math.cos(ph * 2 * math.pi)        # 0 -> 1 -> 0
    r = 170 + 150 * k
    cx, cy = 540, 980
    for i in range(6, 0, -1):
        rr = r + i * 22
        a = 0.06 * (7 - i)
        col = tuple(int(c * a + b * (1 - a)) for c, b in zip(MUSCLE_HI, BG_BOT))
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=col)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(196, 84, 80))
    label(d, "breathe in" if ph < 0.5 else "breathe out", (cx, cy), anchor="mm", size=58)
    label(d, "gentle pressure  ·  never to pain", (540, 1440), anchor="mm", size=40, fill=SOFT)
    label(d, "1 minute each side", (540, 1500), anchor="mm", size=40, fill=SOFT)
    return img


# ---------- safety + CTA ----------

def scene_safety(t, dur):
    img = background()
    d = ImageDraw.Draw(img)
    label(d, "Before you try it", (540, 640), anchor="mm", size=60, fill=ACCENT, alpha=seg(t, 0.2, 0.8))
    items = ["Feel a pulse? Move your fingers.", "Pregnant, recent belly surgery",
             "or a hernia? Skip this one.", "Sharp pain or tingling? Stop."]
    for i, txt in enumerate(items):
        label(d, txt, (540, 770 + i * 80), anchor="mm", size=44, alpha=seg(t, 0.6 + i * 0.4, 1.1 + i * 0.4))
    a = seg(t, 2.6, 3.2)
    d.line([(240, 1140), (840, 1140)], fill=tuple(int(c * a + b * (1 - a)) for c, b in zip(SOFT, BG_BOT)), width=3)
    label(d, "Transformational Massage", (540, 1240), anchor="mm", size=56, alpha=a)
    label(d, "follow for more deep muscle locks", (540, 1320), anchor="mm", size=40, fill=SOFT, alpha=a)
    return img


# ---------- side view: standing -> sitting, psoas shortens ----------

def _bone(d, a, b, w):
    d.line([a, b], fill=BONE, width=w)
    for p in (a, b):
        d.ellipse([p[0] - w * 0.6, p[1] - w * 0.6, p[0] + w * 0.6, p[1] + w * 0.6], fill=BONE)


def scene_sit(t, dur):
    img = background().convert("RGBA")
    d = ImageDraw.Draw(img)
    floor, femur, tibia, lumbar = 1560, 290, 270, 290
    k = seg(t, 0.3, 2.2)                            # 0 standing -> 1 seated
    theta = math.radians(88 * k)                    # hip flexion
    ankle = (650, floor - 20)
    hip = (ankle[0] - femur * math.sin(theta), floor - 20 - tibia - femur * math.cos(theta))
    knee = (hip[0] + femur * math.sin(theta), hip[1] + femur * math.cos(theta))
    hx, hy = hip
    # floor and stool (stool slides in as they sit)
    d.rectangle([80, floor, 1000, floor + 12], fill=(40, 80, 84))
    sa = seg(t, 0.1, 1.4)
    if sa:
        seat_y = floor - 20 - tibia + 30
        sx = 650 - femur - 70 + (1 - sa) * -260
        col = tuple(int(c * sa + b * (1 - sa)) for c, b in zip((70, 110, 115), BG_BOT))
        d.rounded_rectangle([sx - 40, seat_y, sx + 190, seat_y + 26], radius=10, fill=col)
        d.rectangle([sx - 20, seat_y + 26, sx - 4, floor], fill=col)
        d.rectangle([sx + 154, seat_y + 26, sx + 170, floor], fill=col)
    # leg bones
    _bone(d, knee, ankle, 30)
    d.ellipse([ankle[0] - 22, ankle[1] - 12, ankle[0] + 70, ankle[1] + 18], fill=BONE)   # foot
    _bone(d, hip, knee, 38)
    # pelvis (side view blade around the hip joint)
    d.polygon([(hx - 95, hy - 120), (hx + 10, hy - 150), (hx + 70, hy - 60), (hx + 40, hy + 30),
               (hx - 30, hy + 50), (hx - 90, hy - 20)], fill=BONE, outline=BONE_EDGE)
    d.ellipse([hx - 30, hy - 30, hx + 30, hy + 30], fill=BONE_EDGE)                       # hip socket
    d.ellipse([hx - 22, hy - 22, hx + 22, hy + 22], fill=BONE)                            # femoral head
    # lumbar spine: five vertebral bodies above the pelvis, slight curve
    verts = []
    for i in range(5):
        vy = hy - 150 - i * (lumbar / 5)
        vx = hx - 60 + 10 * math.sin(i / 4 * math.pi)
        verts.append((vx, vy))
        d.rounded_rectangle([vx - 32, vy - 24, vx + 32, vy + 24], radius=10, fill=BONE, outline=BONE_EDGE, width=3)
        d.polygon([(vx - 30, vy - 8), (vx - 75, vy - 2), (vx - 30, vy + 12)], fill=BONE_EDGE)  # spinous process
    # two thoracic vertebrae with the lowest ribs curving forward and down
    tx, ty = verts[-1][0], verts[-1][1]
    for j in (1, 2):
        vy = ty - j * (lumbar / 5)
        d.rounded_rectangle([tx - 30, vy - 22, tx + 30, vy + 22], radius=10, fill=BONE, outline=BONE_EDGE, width=3)
        x0, y0 = tx + 20, vy
        d.line([(x0, y0), (x0 + 70, y0 - 6), (x0 + 140, y0 + 22), (x0 + 185, y0 + 75)],
               fill=BONE, width=12, joint="curve")
    # psoas: front of lumbar spine -> over the front of the pelvis -> lesser trochanter
    lt = (hx + 80 * math.sin(theta) - 16 * math.cos(theta), hy + 80 * math.cos(theta) + 16 * math.sin(theta))
    path = [(verts[-1][0] + 44, verts[-1][1]), (verts[2][0] + 50, verts[2][1]),
            (verts[0][0] + 54, verts[0][1] + 20), (hx + 66, hy - 40), lt]
    length = sum(math.dist(a, b) for a, b in zip(path, path[1:]))
    rest = 560.0
    width = int(26 * (rest / length) ** 1.6)
    glow = 0.15 + 0.35 * k
    col = tuple(int(a + (b - a) * glow) for a, b in zip(MUSCLE, MUSCLE_HI))
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(layer).line(path, fill=col + (235,), width=width, joint="curve")
    if k > 0.3:
        img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(12)))
    img.alpha_composite(layer)
    d = ImageDraw.Draw(img)
    # length readout
    a1, a2 = 1 - seg(t, 1.4, 1.8), seg(t, 1.8, 2.2)
    label(d, "standing: psoas long", (540, 1660), anchor="mm", size=44, fill=SOFT, alpha=a1)
    label(d, "sitting: psoas short", (540, 1660), anchor="mm", size=48, fill=MUSCLE_HI, alpha=a2)
    if t > 2.3:   # 'all day' clock ticking round
        ca = seg(t, 2.3, 2.8)
        cx, cy, r = 860, 760, 70
        ring = tuple(int(c * ca + b * (1 - ca)) for c, b in zip(INK, BG_BOT))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=ring, width=6)
        ang = (t - 2.3) * 2.2
        d.line([(cx, cy), (cx + 50 * math.sin(ang), cy - 50 * math.cos(ang))], fill=ring, width=6)
        d.line([(cx, cy), (cx + 32 * math.sin(ang / 12), cy - 32 * math.cos(ang / 12))], fill=ring, width=8)
        label(d, "all day", (cx, cy + r + 40), anchor="mm", size=38, fill=SOFT, alpha=ca)
    return img.convert("RGB")


SCENES = [
    ("01_hook", lambda t, d: scene_anatomy(t, d, "hook")),
    ("02_psoas_path", lambda t, d: scene_anatomy(t, d, "labels")),
    ("03_sit_all_day", scene_sit),
    ("04_deep_muscle_lock", lambda t, d: scene_anatomy(t, d, "lock")),
    ("05_find_it", scene_find),
    ("06_raise_check", scene_raise),
    ("07_breathe_hold", scene_breathe),
    ("08_safety", scene_safety),
]


def render(name, fn, seconds, out_dir: Path, fps=FPS):
    out = out_dir / f"{name}.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset",
                          "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    for i in range(int(seconds * fps)):
        p.stdin.write(fn(i / fps, seconds).tobytes())
    p.stdin.close()
    p.wait()
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--script", type=Path, help="script json, to size each clip to its shot")
    ap.add_argument("--only", help="render one scene, e.g. 04_find_it")
    ap.add_argument("--still", type=float, help="write a PNG at this time instead of a clip")
    args = ap.parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    lengths = [10.0] * len(SCENES)
    if args.script:
        from .. import video
        data = json.loads(args.script.read_text())
        shots = video.shots_from_script(data.get("script", data))
        video.time_shots(shots, None)
        lengths = [max(6.0, sh.seconds * 1.6) for sh in shots]
    for (name, fn), sec in zip(SCENES, lengths):
        if args.only and args.only != name:
            continue
        if args.still is not None:
            fn(args.still, sec).save(args.out_dir / f"{name}.png")
        else:
            print("rendering", name, f"{sec:.1f}s")
            render(name, fn, sec, args.out_dir)


if __name__ == "__main__":
    main()
