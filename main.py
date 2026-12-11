#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M. -- "Soup's Spa Night".

Pure-stdlib vector-style renderer. Draws at 2x and box-downsamples for
antialiasing, then writes a 1024x1024 PNG to /output/entry.png.

The gag: the leftovers have turned the soup pot into a hot-tub spa.
Broccoli, sausage and carrot soak blissfully in the bubbling broth,
cucumber slices on their eyes, a lemon rubber-duck bobbing beside them,
candles lit on the fridge shelf, clock at 3:00, milk carton asleep above.
"""
import math
import os
import struct
import sys
import zlib

S = 2            # supersample factor
W = H = 1024
CW, CH = W * S, H * S
buf = bytearray(CW * CH * 3)

INK = (26, 34, 56)          # outline navy
CREAM = (255, 246, 224)


def _set_span(y, x0, x1, col, alpha=255):
    if y < 0 or y >= CH:
        return
    x0 = max(0, x0); x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    i = (y * CW + x0) * 3
    if alpha >= 255:
        row = bytes(col) * (x1 - x0 + 1)
        buf[i:i + len(row)] = row
    else:
        a = alpha / 255.0
        r, g, b = col
        for x in range(x0, x1 + 1):
            j = (y * CW + x) * 3
            buf[j] = int(buf[j] * (1 - a) + r * a)
            buf[j + 1] = int(buf[j + 1] * (1 - a) + g * a)
            buf[j + 2] = int(buf[j + 2] * (1 - a) + b * a)


def rect(x, y, w, h, col, alpha=255):
    x0, y0 = int(x * S), int(y * S)
    x1, y1 = int((x + w) * S) - 1, int((y + h) * S) - 1
    for yy in range(y0, y1 + 1):
        _set_span(yy, x0, x1, col, alpha)


def ellipse(cx, cy, rx, ry, col, alpha=255):
    y0, y1 = int((cy - ry) * S), int((cy + ry) * S)
    for yy in range(y0, y1 + 1):
        t = ((yy / S) - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _set_span(yy, int((cx - dx) * S), int((cx + dx) * S), col, alpha)


def circle(cx, cy, r, col, alpha=255):
    ellipse(cx, cy, r, r, col, alpha)


def polygon(pts, col, alpha=255):
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys) * S), int(max(ys) * S)
    n = len(pts)
    for yy in range(y0, y1 + 1):
        y = yy / S
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                xs.append(x1 + (y - y1p) * (x2 - x1) / (y2p - y1p))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _set_span(yy, int(xs[i] * S), int(xs[i + 1] * S), col, alpha)


def rrect(x, y, w, h, r, col, alpha=255):
    rect(x + r, y, w - 2 * r, h, col, alpha)
    rect(x, y + r, w, h - 2 * r, col, alpha)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, col, alpha)


def line(x1, y1, x2, y2, w, col, alpha=255):
    """Thick round-capped segment."""
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length * w / 2, dx / length * w / 2
    polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col, alpha)
    circle(x1, y1, w / 2, col, alpha)
    circle(x2, y2, w / 2, col, alpha)


def polyline(pts, w, col, alpha=255):
    for a, b in zip(pts, pts[1:]):
        line(a[0], a[1], b[0], b[1], w, col, alpha)


def arc(cx, cy, r, a0, a1, w, col, alpha=255, ry=None):
    ry = r if ry is None else ry
    steps = max(8, int(abs(a1 - a0) * r / 4))
    pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / steps),
            cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
           for i in range(steps + 1)]
    polyline(pts, w, col, alpha)


def outline_ellipse(cx, cy, rx, ry, fill, lw=7, ink=INK):
    ellipse(cx, cy, rx + lw / 2, ry + lw / 2, ink)
    ellipse(cx, cy, rx - lw / 2, ry - lw / 2, fill)


def outline_rrect(x, y, w, h, r, fill, lw=7, ink=INK):
    rrect(x - lw / 2, y - lw / 2, w + lw, h + lw, r + lw / 2, ink)
    rrect(x + lw / 2, y + lw / 2, w - lw, h - lw, max(2, r - lw / 2), fill)


def outline_poly(pts, fill, lw=7, ink=INK):
    polygon(pts, fill)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        line(a[0], a[1], b[0], b[1], lw, ink)


def gradient(x, y, w, h, top, bottom):
    for i in range(int(h * S)):
        t = i / max(1, int(h * S) - 1)
        col = tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
        _set_span(int(y * S) + i, int(x * S), int((x + w) * S) - 1, col)


# ---------------------------------------------------------------- scene ---

def face_bliss(cx, cy, scale=1.0, eye_dx=34, cucumber=False):
    """Closed happy eyes (or cucumber slices), smile, cheeks."""
    for sgn in (-1, 1):
        ex = cx + sgn * eye_dx * scale
        if cucumber:
            outline_ellipse(ex, cy, 24 * scale, 24 * scale, (168, 224, 150), 5)
            circle(ex, cy, 15 * scale, (214, 242, 190))
            for ang in (0.5, 2.2, 3.9, 5.5):
                circle(ex + 8 * scale * math.cos(ang),
                       cy + 8 * scale * math.sin(ang), 2.6 * scale,
                       (140, 195, 120))
        else:
            arc(ex, cy - 4 * scale, 15 * scale, 0.15 * math.pi,
                0.85 * math.pi, 7 * scale, INK)
        ellipse(cx + sgn * (eye_dx + 26) * scale, cy + 26 * scale,
                 15 * scale, 9 * scale, (255, 150, 150), 130)
    arc(cx, cy + (27 if cucumber else 16) * scale, 19 * scale,
        0.12 * math.pi, 0.88 * math.pi, 7 * scale, INK)


def draw():
    # dark kitchen around the fridge
    gradient(0, 0, W, H, (10, 14, 34), (4, 6, 18))
    for sx, sy, sr in ((60, 90, 3), (950, 70, 3), (40, 500, 2), (985, 430, 2),
                       (90, 940, 3), (940, 950, 3), (500, 26, 2)):
        circle(sx, sy, sr, (200, 215, 255), 160)

    # fridge interior
    outline_rrect(64, 44, 896, 936, 46, (196, 226, 236), 10)
    gradient(84, 64, 856, 896, (222, 242, 247), (168, 205, 224))
    # side-wall shading
    rect(84, 64, 46, 896, (140, 180, 205), 90)
    rect(894, 64, 46, 896, (140, 180, 205), 90)
    # bulb glow
    for r, a in ((215, 22), (165, 30), (120, 40), (78, 50)):
        ellipse(512, 190, r, r * 0.72, (255, 226, 150), a)

    # top shelf
    rect(110, 292, 804, 16, (240, 250, 252))
    line(110, 308, 914, 308, 6, (120, 160, 185))

    # sleeping milk carton (left, top shelf)
    outline_poly([(150, 292), (150, 190), (196, 152), (242, 190), (242, 292)],
                 (250, 252, 255), 7)
    polygon([(150, 190), (196, 152), (242, 190)], (96, 165, 230))
    line(150, 190, 242, 190, 6, INK)
    rect(150, 246, 92, 32, (96, 165, 230))
    arc(178, 216, 9, 0.1 * math.pi, 0.9 * math.pi, 5, INK)
    arc(214, 216, 9, 0.1 * math.pi, 0.9 * math.pi, 5, INK)
    circle(196, 262, 10, CREAM)                      # moon badge
    circle(201, 258, 8, (96, 165, 230))
    # Zzz
    for zx, zy, zs in ((268, 168, 13), (292, 140, 18), (322, 106, 24)):
        polyline([(zx - zs / 2, zy - zs / 2), (zx + zs / 2, zy - zs / 2),
                  (zx - zs / 2, zy + zs / 2), (zx + zs / 2, zy + zs / 2)],
                 6, (90, 120, 190))

    # pickle jar watching (right, top shelf) -- one pickle awake, grinning
    outline_rrect(742, 168, 118, 124, 16, (214, 240, 244), 7)
    rect(742, 168, 118, 22, (230, 90, 80))
    line(742, 190, 860, 190, 6, INK)
    for px, ph in ((772, 78), (806, 92), (834, 70)):
        outline_rrect(px - 13, 292 - ph, 26, ph, 13, (92, 178, 92), 5)
    circle(798, 238, 4, INK); circle(816, 238, 4, INK)
    arc(807, 246, 9, 0.1 * math.pi, 0.9 * math.pi, 5, INK)

    # wall clock: 3:00
    outline_ellipse(512, 168, 62, 62, CREAM, 8)
    for ang in range(0, 360, 90):
        a = math.radians(ang)
        line(512 + 46 * math.sin(a), 168 - 46 * math.cos(a),
             512 + 54 * math.sin(a), 168 - 54 * math.cos(a), 6, INK)
    line(512, 168, 512, 128, 8, INK)                 # minute hand up
    line(512, 168, 548, 168, 10, (230, 90, 80))      # hour hand at 3
    circle(512, 168, 8, INK)

    # fridge bulb
    line(392, 64, 392, 96, 6, INK)
    outline_ellipse(392, 116, 22, 26, (255, 232, 150), 6)
    circle(392, 116, 9, (255, 252, 220))

    # shelf the pot sits on + crisper below
    rect(110, 902, 804, 16, (240, 250, 252))
    line(110, 918, 914, 918, 6, (120, 160, 185))
    outline_rrect(150, 930, 724, 40, 14, (186, 220, 232), 5)
    rrect(452, 942, 120, 12, 6, (120, 160, 185))

    # spa candles on the shelf, flanking the pot
    for cx in (168, 856):
        ellipse(cx, 880, 62, 40, (255, 205, 110), 60)
        outline_rrect(cx - 24, 838, 48, 64, 8, (255, 240, 214), 6)
        ellipse(cx, 838, 24, 8, (255, 226, 180))
        polygon([(cx, 792), (cx - 11, 822), (cx + 11, 822)], (255, 160, 60))
        polygon([(cx, 804), (cx - 6, 822), (cx + 6, 822)], (255, 220, 120))

    # ---------------- the pot ----------------
    # handles
    arc(196, 640, 42, 0.5 * math.pi, 1.5 * math.pi, 17, INK)
    arc(196, 640, 42, 0.5 * math.pi, 1.5 * math.pi, 9, (70, 84, 110))
    arc(828, 640, 42, -0.5 * math.pi, 0.5 * math.pi, 17, INK)
    arc(828, 640, 42, -0.5 * math.pi, 0.5 * math.pi, 9, (70, 84, 110))

    # characters first (bodies go behind the soup surface / pot front)

    # sausage, centre-back, towel turban, arms draped wide
    line(452, 560, 356, 626, 30, INK)
    line(452, 560, 356, 626, 20, (232, 128, 118))
    line(572, 560, 668, 626, 30, INK)
    line(572, 560, 668, 626, 20, (232, 128, 118))
    circle(350, 630, 17, INK); circle(350, 630, 12, (232, 128, 118))
    circle(674, 630, 17, INK); circle(674, 630, 12, (232, 128, 118))
    outline_rrect(452, 372, 120, 238, 58, (240, 140, 128), 8)
    ellipse(486, 470, 17, 78, (255, 190, 178), 120)      # sheen
    # shower cap
    outline_ellipse(512, 390, 80, 46, (168, 224, 232), 7)
    for dx, dy in ((-48, -14), (-16, -26), (20, -24), (50, -10), (0, -6)):
        circle(512 + dx, 390 + dy, 7, (255, 255, 255), 170)
    arc(512, 402, 72, 0.08 * math.pi, 0.92 * math.pi, 9, (110, 190, 205), ry=34)
    face_bliss(512, 482, 1.05, eye_dx=36, cucumber=True)

    # broccoli, left
    outline_poly([(290, 622), (302, 462), (378, 462), (390, 622)],
                 (178, 222, 150), 8)
    line(306, 560, 238, 616, 28, INK)
    line(306, 560, 238, 616, 18, (140, 205, 120))
    circle(234, 620, 16, INK); circle(234, 620, 11, (140, 205, 120))
    for fx, fy, fr in ((268, 440, 46), (340, 404, 56), (404, 440, 46),
                       (302, 464, 42), (372, 464, 42), (340, 440, 48)):
        circle(fx, fy, fr + 4, INK)
    for fx, fy, fr in ((268, 440, 46), (340, 404, 56), (404, 440, 46),
                       (302, 464, 42), (372, 464, 42), (340, 440, 48)):
        circle(fx, fy, fr - 3, (64, 168, 88))
    for fx, fy in ((312, 418), (366, 412), (340, 452), (282, 452), (392, 454)):
        circle(fx, fy, 9, (110, 205, 125))
    face_bliss(340, 516, 0.92, eye_dx=31, cucumber=True)

    # carrot, right, tilted, leafy hair, cucumber eyes
    outline_poly([(648, 438), (742, 420), (724, 622), (676, 622)],
                 (248, 138, 52), 8)
    for leaf in ([(660, 436), (632, 372), (668, 356), (682, 428)],
                 [(692, 428), (688, 348), (722, 344), (714, 424)],
                 [(722, 430), (744, 362), (772, 378), (738, 434)]):
        outline_poly(leaf, (74, 185, 96), 6)
    line(724, 560, 792, 616, 28, INK)
    line(724, 560, 792, 616, 18, (248, 138, 52))
    circle(796, 620, 16, INK); circle(796, 620, 11, (248, 138, 52))
    for yy, x0, x1 in ((596, 676, 706), (612, 700, 722)):
        line(x0, yy, x1, yy, 6, (214, 104, 34))
    face_bliss(694, 502, 0.95, eye_dx=32, cucumber=True)

    # pot body (front) + soup surface
    outline_poly([(206, 618), (818, 618), (772, 902), (252, 902)],
                 (84, 102, 138), 9)
    polygon([(250, 640), (330, 640), (306, 880), (268, 880)], (120, 140, 178))
    polygon([(700, 640), (774, 640), (742, 880), (716, 880)], (62, 78, 110))
    # soup
    outline_ellipse(512, 618, 306, 58, (250, 178, 84), 8)
    ellipse(512, 612, 272, 44, (252, 196, 108))
    # broth swirls + veg bits + bubbles
    arc(360, 622, 56, 0.1 * math.pi, 1.2 * math.pi, 7, (238, 150, 64), ry=17)
    arc(660, 626, 62, 0.9 * math.pi, 2.0 * math.pi, 7, (238, 150, 64), ry=18)
    for bx, by, br in ((300, 606, 13), (430, 638, 10), (590, 640, 12),
                       (716, 604, 11), (512, 648, 9), (376, 640, 8),
                       (648, 640, 8)):
        outline_ellipse(bx, by, br, br * 0.72, (255, 230, 170), 4)
    for px, py in ((452, 612), (560, 606), (330, 630), (690, 630)):
        circle(px, py, 9, (96, 190, 96))
        circle(px - 3, py - 3, 3, (160, 230, 160))
    # foam ring where bodies meet broth
    for fx in (300, 348, 470, 512, 556, 662, 706):
        circle(fx, 600, 15, (255, 244, 214))
        circle(fx + 20, 608, 11, (255, 244, 214))

    # towel draped over the rim
    outline_rrect(634, 640, 104, 152, 18, (255, 205, 214), 6)
    line(634, 674, 738, 674, 6, (240, 160, 180))
    line(634, 750, 738, 750, 8, (255, 255, 255))
    line(634, 768, 738, 768, 8, (255, 255, 255))

    # lemon rubber-duck bobbing front-left on the broth
    outline_ellipse(392, 656, 44, 30, (250, 214, 64), 6)
    outline_ellipse(424, 626, 24, 24, (250, 214, 64), 6)
    polygon([(444, 622), (470, 630), (444, 640)], (248, 138, 52))
    line(444, 622, 470, 630, 5, INK); line(444, 640, 470, 630, 5, INK)
    circle(430, 620, 5, INK)
    arc(388, 652, 22, 0.15 * math.pi, 0.85 * math.pi, 6, (224, 178, 40), ry=15)
    arc(392, 690, 52, 0.1 * math.pi, 0.9 * math.pi, 6, (255, 240, 200), ry=14)

    # pot label heart (no words -- just love)
    hx, hy, hs = 512, 758, 34
    polygon([(hx, hy + hs), (hx - hs * 1.15, hy - hs * 0.25),
             (hx + hs * 1.15, hy - hs * 0.25)], (240, 110, 130))
    circle(hx - hs * 0.56, hy - hs * 0.32, hs * 0.62, (240, 110, 130))
    circle(hx + hs * 0.56, hy - hs * 0.32, hs * 0.62, (240, 110, 130))
    circle(hx - 16, hy - 14, 7, (255, 190, 200))

    # small steam hearts above the bathers
    for hx2, hy2, hs2 in ((440, 348, 15), (590, 340, 12)):
        polygon([(hx2, hy2 + hs2), (hx2 - hs2 * 1.15, hy2 - hs2 * 0.25),
                 (hx2 + hs2 * 1.15, hy2 - hs2 * 0.25)], (255, 150, 170), 200)
        circle(hx2 - hs2 * 0.56, hy2 - hs2 * 0.32, hs2 * 0.62,
               (255, 150, 170), 200)
        circle(hx2 + hs2 * 0.56, hy2 - hs2 * 0.32, hs2 * 0.62,
               (255, 150, 170), 200)

    # fridge door edge hint on the right (we are looking in)
    rrect(902, 64, 38, 896, 18, (226, 244, 248), 200)
    line(902, 64, 902, 960, 6, (120, 160, 185))
    rrect(914, 380, 14, 220, 7, (170, 205, 225))


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            i = (y * W + x) * 3
            for k in range(3):
                total = 0
                for dy in range(S):
                    base = ((y * S + dy) * CW + x * S) * 3 + k
                    for dx in range(S):
                        total += buf[base + dx * 3]
                out[i + k] = total // (S * S)
    return out


def write_png(path, pixels):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    draw()
    pixels = downsample()
    if len(sys.argv) > 1:
        out = sys.argv[1]
    elif os.path.isdir("/output"):
        out = "/output/entry.png"
    else:
        out = "entry.png"
    parent = os.path.dirname(out)
    if parent:
        os.makedirs(parent, exist_ok=True)
    size = write_png(out, pixels)
    print(f"wrote {out} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
