#!/usr/bin/env python3
"""Caught Red-Handed: The Guilty Cat.

Pure standard library. A small supersampled rasterizer (ellipses, polygons,
capsules, bezier stamps) draws one wordless cartoon scene and writes a
deterministic 1024x1024 PNG: a fat orange tabby sitting on a kitchen table
beside a freshly knocked-over coffee mug, one paw still raised and dripping,
eyes glancing away, the other paw pressed to its chest in mock offence.
Coffee paw prints behind it give the whole game away.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)

# palette
INK = (74, 44, 28)          # warm dark brown outline
CREAM_WALL = (250, 238, 214)
WALL_LOW = (243, 222, 186)
SKY = (186, 226, 240)
SUN = (255, 224, 130)
LEAF = (96, 168, 92)
LEAF_D = (66, 132, 70)
WOOD = (196, 138, 82)
WOOD_L = (214, 158, 100)
WOOD_D = (150, 98, 56)
WOOD_FRONT = (128, 82, 46)
CAT = (244, 150, 52)
CAT_D = (214, 110, 34)
CAT_STRIPE = (196, 92, 28)
CAT_CREAM = (255, 240, 216)
PINK = (244, 138, 152)
NOSE = (232, 96, 116)
COFFEE = (92, 52, 28)
COFFEE_L = (128, 78, 42)
TEAL = (38, 150, 160)
TEAL_D = (26, 116, 128)
WHITE = (255, 253, 248)
GOLD = (222, 164, 76)
GOLD_D = (188, 128, 50)


def _span(y, x0, x1, color, alpha):
    """Fill one supersampled row span [x0, x1)."""
    if y < 0 or y >= SH:
        return
    x0 = max(0, x0)
    x1 = min(SW, x1)
    if x1 <= x0:
        return
    i = (y * SW + x0) * 3
    n = x1 - x0
    if alpha >= 255:
        buf[i:i + n * 3] = bytes(color) * n
    else:
        r, g, b = color
        ia = 255 - alpha
        for k in range(i, i + n * 3, 3):
            buf[k] = (r * alpha + buf[k] * ia) // 255
            buf[k + 1] = (g * alpha + buf[k + 1] * ia) // 255
            buf[k + 2] = (b * alpha + buf[k + 2] * ia) // 255


def rect(x, y, w, h, color, alpha=255):
    x0, x1 = int(x * SS), int((x + w) * SS)
    for yy in range(int(y * SS), int((y + h) * SS)):
        _span(yy, x0, x1, color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=255, rot=0.0):
    if rot == 0.0:
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - dy * dy)
            _span(yy, int((cx - dx) * SS), int((cx + dx) * SS), color, alpha)
        return
    ca, sa = math.cos(rot), math.sin(rot)
    reach = max(rx, ry)
    for yy in range(int((cy - reach) * SS), int((cy + reach) * SS) + 1):
        py = yy / SS - cy
        run = None
        for xx in range(int((cx - reach) * SS), int((cx + reach) * SS) + 1):
            px = xx / SS - cx
            u = (px * ca + py * sa) / rx
            v = (-px * sa + py * ca) / ry
            inside = u * u + v * v <= 1.0
            if inside and run is None:
                run = xx
            elif not inside and run is not None:
                _span(yy, run, xx, color, alpha)
                run = None
        if run is not None:
            _span(yy, run, int((cx + reach) * SS) + 1, color, alpha)


def poly(points, color, alpha=255):
    ys = [p[1] for p in points]
    for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
        yc = yy / SS
        xs = []
        n = len(points)
        for i in range(n):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(yy, int(xs[i] * SS), int(xs[i + 1] * SS), color, alpha)


def capsule(p1, p2, width, color, alpha=255):
    dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    steps = max(2, int(dist / max(2.0, width * 0.22)))
    r = width / 2.0
    for i in range(steps + 1):
        t = i / steps
        ellipse(p1[0] + (p2[0] - p1[0]) * t,
                p1[1] + (p2[1] - p1[1]) * t, r, r, color, alpha)


def bezier(p0, p1, p2, p3, width, color, alpha=255, taper=0.0):
    steps = 60
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0]
             + 3 * mt * t * t * p2[0] + t ** 3 * p3[0])
        y = (mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1]
             + 3 * mt * t * t * p2[1] + t ** 3 * p3[1])
        r = width / 2.0 * (1.0 - taper * t)
        if r > 0.6:
            ellipse(x, y, r, r, color, alpha)


def arc(cx, cy, rx, ry, a0, a1, width, color, alpha=255):
    steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 4))
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        ellipse(cx + rx * math.cos(a), cy + ry * math.sin(a),
                width / 2.0, width / 2.0, color, alpha)


def teardrop(cx, cy, r, length, color, alpha=255):
    """A hanging drip: round bottom, pointed top."""
    poly([(cx - r * 0.82, cy), (cx, cy - length), (cx + r * 0.82, cy)],
         color, alpha)
    ellipse(cx, cy, r, r * 1.08, color, alpha)


def pawprint(cx, cy, s, color, alpha=255, rot=0.0):
    ellipse(cx, cy, 15 * s, 12 * s, color, alpha, rot)
    for dx, dy in ((-17, -13), (-6, -19), (6, -19), (17, -13)):
        ca, sa = math.cos(rot), math.sin(rot)
        ellipse(cx + (dx * ca - dy * sa) * s, cy + (dx * sa + dy * ca) * s,
                6.5 * s, 8.5 * s, color, alpha, rot)


def outlined_ellipse(cx, cy, rx, ry, color, rot=0.0, ow=7):
    ellipse(cx, cy, rx + ow, ry + ow, INK, 255, rot)
    ellipse(cx, cy, rx, ry, color, 255, rot)


# ---------------------------------------------------------------- scene
def draw_room():
    # wall gradient
    for y in range(0, 650):
        t = y / 650.0
        c = tuple(int(CREAM_WALL[i] + (WALL_LOW[i] - CREAM_WALL[i]) * t)
                  for i in range(3))
        rect(0, y, W, 1, c)
    rect(0, 650, W, H - 650, WALL_LOW)
    # window, top-left
    rect(56, 56, 286, 386, WHITE)
    rect(72, 72, 254, 354, SKY)
    ellipse(150, 150, 44, 44, SUN)
    ellipse(150, 150, 60, 60, SUN, 60)
    poly([(72, 426), (72, 330), (180, 268), (262, 340), (326, 300),
          (326, 426)], LEAF, 200)
    poly([(72, 426), (72, 372), (200, 322), (326, 378), (326, 426)], LEAF_D, 220)
    rect(192, 72, 12, 354, WHITE)
    rect(72, 240, 254, 12, WHITE)
    rect(44, 438, 310, 18, WOOD_L)                      # sill
    # plant on the sill
    poly([(118, 438), (128, 396), (176, 396), (186, 438)], (198, 104, 66))
    rect(124, 388, 56, 12, (172, 86, 52))
    for dx, dy, r in ((-26, -34, 24), (0, -52, 28), (28, -32, 23),
                      (-12, -20, 20), (16, -18, 19)):
        ellipse(152 + dx, 392 + dy, r, r * 0.82, LEAF)
    # framed cat portrait, top-center
    rect(512, 66, 168, 196, WOOD_D)
    rect(526, 80, 140, 168, (252, 244, 224))
    poly([(556, 150), (548, 108), (584, 132)], CAT_D)
    poly([(636, 150), (644, 108), (608, 132)], CAT_D)
    ellipse(596, 176, 52, 46, CAT)
    ellipse(578, 170, 6, 8, INK)
    ellipse(614, 170, 6, 8, INK)
    poly([(590, 188), (602, 188), (596, 196)], NOSE)
    # shelf with jars, top-right
    rect(716, 196, 272, 16, WOOD)
    rect(716, 212, 272, 6, WOOD_D)
    for x, w, h, c in ((736, 52, 74, (226, 196, 150)),
                       (800, 44, 58, TEAL),
                       (856, 56, 82, (214, 150, 110)),
                       (924, 48, 64, (188, 200, 170))):
        rect(x, 196 - h, w, h, c)
        rect(x - 3, 196 - h - 12, w + 6, 13, WOOD_D)
        rect(x + 6, 196 - h + 10, 9, h - 24, WHITE, 70)
    # hanging plant from shelf end
    capsule((742, 212), (736, 286), 7, LEAF_D)
    for dx, dy in ((-14, 40), (12, 58), (-10, 82), (10, 104)):
        ellipse(740 + dx, 212 + dy, 15, 11, LEAF, 255, 0.5)


def draw_table():
    poly([(0, 648), (W, 606), (W, 918), (0, 958)], WOOD)
    poly([(0, 648), (W, 606), (W, 700), (0, 742)], WOOD_L, 120)
    # plank seams converging slightly
    for x_top, x_bot in ((170, 110), (420, 400), (670, 700), (900, 960)):
        capsule((x_top, 640), (x_bot, 946), 5, WOOD_D, 130)
    capsule((0, 800), (W, 762), 4, WOOD_D, 90)
    # front edge
    poly([(0, 958), (W, 918), (W, H), (0, H)], WOOD_FRONT)
    capsule((0, 958), (W, 918), 7, WOOD_D)
    # checked cloth, bottom-left corner
    poly([(0, 856), (196, 838), (238, 958), (0, 1000)], (252, 246, 232))
    for i in range(4):
        capsule((8 + i * 52, 852 - i * 4), (44 + i * 52, 992 - i * 8),
                13, (238, 150, 80), 170)
    for i in range(3):
        capsule((0, 884 + i * 40), (214 - i * 8, 862 + i * 40),
                13, (238, 150, 80), 170)


def draw_evidence_and_spill():
    # soft shadows
    ellipse(392, 892, 238, 44, INK, 52)
    ellipse(800, 806, 168, 34, INK, 52)
    # coffee paw-print trail sneaking in from the left, across the cloth
    pawprint(84, 676, 1.0, COFFEE, 200, -0.35)
    pawprint(96, 902, 1.15, COFFEE, 215, 0.3)
    pawprint(176, 852, 1.05, COFFEE, 200, -0.25)
    # the puddle: overlapping glossy blobs reaching for the viewer
    for cx, cy, rx, ry in ((760, 828, 252, 72), (640, 806, 130, 48),
                           (884, 800, 140, 52), (736, 872, 196, 54),
                           (580, 848, 84, 34)):
        ellipse(cx, cy, rx, ry, COFFEE)
    for cx, cy, rx, ry in ((748, 820, 208, 54), (700, 856, 150, 38)):
        ellipse(cx, cy, rx, ry, COFFEE_L, 150)
    arc(760, 828, 168, 44, math.pi * 1.14, math.pi * 1.44, 7, WHITE, 55)
    arc(856, 800, 88, 28, math.pi * 1.16, math.pi * 1.46, 6, WHITE, 45)
    for cx, cy, r in ((512, 884, 13), (556, 830, 9), (968, 862, 15),
                      (928, 902, 10), (664, 916, 11)):
        ellipse(cx, cy, r, r * 0.62, COFFEE)
    # drips escaping over the front edge
    capsule((648, 884), (648, 946), 15, COFFEE)
    teardrop(648, 978, 15, 44, COFFEE)
    capsule((824, 872), (824, 930), 12, COFFEE)
    teardrop(824, 958, 12, 38, COFFEE)


def draw_cat():
    # tail curling round the left side, striped
    bezier((238, 846), (96, 852), (84, 700), (168, 640), 74, INK)
    bezier((238, 846), (96, 852), (84, 700), (168, 640), 60, CAT)
    for p1, p2 in (((128, 806), (168, 786)), ((112, 736), (152, 724)),
                   ((132, 672), (168, 678))):
        capsule(p1, p2, 17, CAT_STRIPE, 200)
    # body
    outlined_ellipse(392, 668, 214, 238, CAT, ow=8)
    ellipse(400, 742, 128, 162, CAT_CREAM)              # belly
    # body stripes down both flanks
    for sx, sy, ex, ey in ((206, 600, 252, 624), (196, 684, 246, 700),
                           (212, 768, 258, 776), (578, 600, 532, 624),
                           (588, 684, 538, 700), (572, 768, 526, 776)):
        capsule((sx, sy), (ex, ey), 19, CAT_STRIPE, 190)
    # feet
    outlined_ellipse(282, 886, 74, 34, CAT, ow=6)
    outlined_ellipse(508, 886, 74, 34, CAT, ow=6)
    for fx in (282, 508):
        for dx in (-26, 0, 26):
            capsule((fx + dx, 866), (fx + dx, 892), 6, CAT_STRIPE, 200)
    # raised arm: the one that did it, still up by the mug
    capsule((536, 580), (646, 404), 92, INK)
    capsule((536, 580), (646, 404), 78, CAT)
    capsule((588, 512), (624, 486), 16, CAT_STRIPE, 190)
    outlined_ellipse(662, 376, 56, 66, CAT, rot=-0.35, ow=7)
    ellipse(662, 392, 26, 20, PINK, 255, -0.35)         # main pad
    for dx, dy in ((-34, -34), (-12, -46), (12, -46), (34, -32)):
        ellipse(662 + dx, 376 + dy, 11, 14, PINK, 255, -0.35)
    # coffee dripping off the guilty paw
    teardrop(634, 492, 11, 34, COFFEE)
    teardrop(676, 540, 9, 28, COFFEE)
    ellipse(648, 596, 14, 7, COFFEE)
    # paw pressed to chest in mock offence
    capsule((292, 596), (398, 656), 84, INK)
    capsule((292, 596), (398, 656), 70, CAT)
    outlined_ellipse(412, 662, 48, 42, CAT, rot=0.4, ow=6)
    for dx, dy in ((-18, 20), (2, 26), (22, 18)):
        capsule((412 + dx, 662 + dy - 14), (412 + dx, 662 + dy + 6),
                6, CAT_STRIPE, 200)
    # flattened ears, pointing sideways in alarm
    poly([(268, 252), (118, 292), (206, 402)], INK)
    poly([(262, 268), (146, 300), (214, 386)], CAT)
    poly([(240, 292), (176, 310), (218, 362)], PINK)
    poly([(516, 252), (648, 272), (580, 398)], INK)
    poly([(522, 268), (622, 284), (570, 382)], CAT)
    poly([(544, 292), (598, 302), (562, 358)], PINK)
    # head
    outlined_ellipse(392, 376, 182, 168, CAT, ow=8)
    ellipse(392, 452, 118, 84, CAT_CREAM)               # muzzle / chin
    # forehead stripes
    for dx in (-52, 0, 52):
        capsule((392 + dx, 222), (392 + dx * 1.12, 272), 17, CAT_STRIPE, 200)
    for sx, sy, ex, ey in ((232, 360, 272, 372), (552, 360, 512, 372)):
        capsule((sx, sy), (ex, ey), 15, CAT_STRIPE, 180)
    # huge eyes, glancing hard AWAY from the spill (to the left)
    outlined_ellipse(318, 362, 60, 74, WHITE, ow=6)
    outlined_ellipse(468, 362, 60, 74, WHITE, ow=6)
    ellipse(290, 368, 27, 40, INK)
    ellipse(440, 368, 27, 40, INK)
    ellipse(281, 350, 10, 13, WHITE)
    ellipse(431, 350, 10, 13, WHITE)
    ellipse(300, 388, 5, 6, WHITE, 200)
    ellipse(450, 388, 5, 6, WHITE, 200)
    # raised worried brows, inner ends up
    capsule((258, 292), (352, 258), 15, INK)
    capsule((434, 258), (528, 292), 15, INK)
    # nose and small wavy guilty mouth
    poly([(372, 436), (412, 436), (392, 458)], NOSE)
    pts = [(392 + dx, 478 + (7 if i % 2 else -7))
           for i, dx in enumerate((-44, -30, -15, 0, 15, 30, 44))]
    for a, b in zip(pts, pts[1:]):
        capsule(a, b, 8, INK)
    # coffee splash on the cheek: more evidence
    ellipse(522, 452, 17, 12, COFFEE, 235, 0.4)
    ellipse(546, 432, 9, 7, COFFEE, 235)
    ellipse(540, 470, 7, 9, COFFEE, 235)
    # drooping whiskers
    for p1, p2 in (((300, 448), (168, 428)), ((298, 472), (176, 484)),
                   ((484, 448), (612, 424)), ((486, 472), (604, 488))):
        capsule(p1, p2, 5, INK, 150)


def draw_mug_and_extras():
    # croissant on a plate, far right, untouched (suspiciously)
    ellipse(948, 612, 76, 20, INK, 60)
    outlined_ellipse(948, 600, 74, 20, WHITE, ow=4)
    ellipse(948, 578, 46, 30, GOLD, 255, -0.15)
    ellipse(906, 590, 26, 19, GOLD, 255, 0.5)
    ellipse(990, 590, 26, 19, GOLD, 255, -0.5)
    for a in (0.35, 0.55, 0.75):
        arc(948, 580, 40, 26, math.pi * a, math.pi * (a + 0.12), 7, GOLD_D)
    # mug handle, behind the body
    arc(896, 700, 56, 62, -1.25, 1.25, 30, INK)
    arc(896, 700, 56, 62, -1.25, 1.25, 18, TEAL)
    # tipped mug body
    outlined_ellipse(800, 702, 118, 92, TEAL, rot=-0.14, ow=8)
    ellipse(826, 700, 74, 88, WHITE, 255, -0.14)
    ellipse(852, 698, 48, 84, TEAL, 255, -0.14)
    pawprint(822, 706, 1.25, (240, 140, 60), 255, -0.14)
    # open mouth of the mug, facing the cat, coffee still pouring
    outlined_ellipse(700, 714, 42, 82, TEAL_D, rot=-0.14, ow=7)
    ellipse(700, 714, 31, 70, (52, 34, 24), 255, -0.14)
    ellipse(694, 742, 24, 42, COFFEE, 255, -0.14)
    poly([(676, 736), (712, 744), (730, 834), (684, 834)], COFFEE)
    poly([(688, 742), (704, 748), (714, 830), (696, 830)], COFFEE_L)
    ellipse(707, 836, 40, 13, COFFEE_L, 190)
    for cx, cy, r in ((664, 806, 10), (748, 800, 8), (700, 852, 9)):
        ellipse(cx, cy, r, r * 0.7, COFFEE)
    # steam curls rising off the spill
    bezier((752, 612), (716, 548), (788, 500), (750, 428), 17, WHITE, 130, 0.55)
    bezier((848, 600), (816, 540), (880, 496), (846, 432), 14, WHITE, 110, 0.55)


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        r0 = (2 * y) * SW * 3
        r1 = (2 * y + 1) * SW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    draw_room()
    draw_table()
    draw_evidence_and_spill()
    draw_cat()
    draw_mug_and_extras()
    if os.path.isdir("/output"):
        out_dir = "/output"
    else:
        out_dir = os.path.join(os.getcwd(), "output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), downsample())


if __name__ == "__main__":
    main()
