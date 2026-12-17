"""Sofa Fluff Denial: a golden retriever pleading innocence.

Draws one 1024x1024 editorial-cartoon scene with nothing but the
standard library: a proud golden retriever sits bolt upright in a
blizzard of exploded sofa-cushion fluff, one torn cushion behind it,
a tuft of stuffing on its head and another at the corner of its
mouth, eyes sliding sideways under raised brows.  A speech bubble
delivers the verdict: IT WASN'T ME.

Rendering is a tiny scanline rasteriser over a bytearray frame
buffer (rectangles, ellipses, polygons, thick strokes, a 5x7 bitmap
font), finished with a hand-rolled PNG encoder (zlib + CRC32).
"""

import os
import struct
import zlib

W = H = 1024

WALL = (246, 231, 200)
WALL_SHADE = (236, 214, 172)
FLOOR = (176, 122, 69)
FLOOR_LINE = (146, 96, 50)
RUG = (154, 62, 58)
RUG_RING = (222, 178, 106)
SOFA = (42, 127, 127)
SOFA_DARK = (31, 99, 102)
SOFA_LIGHT = (74, 158, 156)
CUSHION = (238, 183, 84)
CUSHION_TORN = (226, 164, 66)
HOLE = (74, 48, 32)
FLUFF = (255, 253, 248)
FLUFF_SHADE = (214, 210, 198)
DOG = (224, 168, 62)
DOG_DARK = (186, 130, 40)
DOG_CREAM = (248, 226, 176)
NOSE = (52, 38, 34)
INK = (43, 34, 30)
COLLAR = (196, 52, 52)
TAG = (244, 197, 66)
WHITE = (255, 255, 255)

FONT = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    "'": ("00100", "00100", "01000", "00000", "00000", "00000", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    " ": ("00000",) * 7,
}


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def span(self, y, x0, x1, colour):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        row = y * W * 3
        self.px[row + x0 * 3:row + (x1 + 1) * 3] = bytes(colour) * (x1 - x0 + 1)

    def rect(self, x0, y0, x1, y1, colour):
        for y in range(y0, y1 + 1):
            self.span(y, x0, x1, colour)

    def ellipse(self, cx, cy, rx, ry, colour):
        for dy in range(-ry, ry + 1):
            t = 1.0 - (dy * dy) / float(ry * ry)
            if t < 0:
                continue
            dx = int(rx * (t ** 0.5))
            self.span(cy + dy, cx - dx, cx + dx, colour)

    def circle(self, cx, cy, r, colour):
        self.ellipse(cx, cy, r, r, colour)

    def rrect(self, x0, y0, x1, y1, r, colour):
        self.rect(x0 + r, y0, x1 - r, y1, colour)
        self.rect(x0, y0 + r, x1, y1 - r, colour)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, colour)

    def poly(self, points, colour):
        ys = [p[1] for p in points]
        for y in range(min(ys), max(ys) + 1):
            nodes = []
            for i in range(len(points)):
                x_a, y_a = points[i]
                x_b, y_b = points[(i + 1) % len(points)]
                if y_a == y_b:
                    continue
                if (y_a <= y < y_b) or (y_b <= y < y_a):
                    nodes.append(x_a + (y - y_a) * (x_b - x_a) / (y_b - y_a))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, int(nodes[i]), int(nodes[i + 1]), colour)

    def stroke(self, x0, y0, x1, y1, width, colour):
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for i in range(steps + 1):
            x = x0 + (x1 - x0) * i // steps
            y = y0 + (y1 - y0) * i // steps
            self.circle(x, y, width // 2, colour)

    def arc(self, cx, cy, r, a0, a1, width, colour):
        import math
        steps = 64
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pt = (int(cx + r * math.cos(a)), int(cy + r * math.sin(a)))
            if prev is not None:
                self.stroke(prev[0], prev[1], pt[0], pt[1], width, colour)
            prev = pt

    def text(self, x, y, s, scale, colour):
        cx = x
        for ch in s:
            glyph = FONT[ch]
            for gy, row in enumerate(glyph):
                for gx, bit in enumerate(row):
                    if bit == "1":
                        self.rect(cx + gx * scale, y + gy * scale,
                                  cx + gx * scale + scale - 1,
                                  y + gy * scale + scale - 1, colour)
            cx += 6 * scale
        return cx

    def text_width(self, s, scale):
        return len(s) * 6 * scale - scale

    def cloud(self, cx, cy, r):
        """One puff of cushion fluff: shaded base, white lobes."""
        self.ellipse(cx + 4, cy + r // 3, r, r // 2, FLUFF_SHADE)
        for dx, dy, rr in ((-r // 2, 0, r * 3 // 5), (0, -r // 3, r * 3 // 4),
                           (r // 2, 0, r * 3 // 5), (-r // 4, r // 4, r // 2),
                           (r // 4, r // 4, r // 2)):
            self.circle(cx + dx, cy + dy, rr, FLUFF)


def draw(c):
    # Room: warm wall, skirting, plank floor, oval rug.
    c.rect(0, 0, W - 1, 699, WALL)
    c.rect(0, 640, W - 1, 699, WALL_SHADE)
    c.rect(0, 700, W - 1, H - 1, FLOOR)
    for y in (760, 830, 905, 975):
        c.rect(0, y, W - 1, y + 5, FLOOR_LINE)
    for x in (140, 420, 700, 920):
        c.rect(x, 700, x + 5, H - 1, FLOOR_LINE)
    c.ellipse(512, 905, 430, 105, RUG_RING)
    c.ellipse(512, 905, 405, 92, RUG)

    # A crooked picture frame, knocked askew by the incident.
    c.poly([(96, 120), (300, 96), (316, 268), (112, 292)], DOG_DARK)
    c.poly([(118, 140), (284, 120), (296, 250), (130, 270)], (178, 216, 228))
    c.circle(232, 168, 26, TAG)
    c.poly([(130, 268), (196, 196), (248, 244), (282, 214), (294, 252)], SOFA)

    # The sofa: high back, rolled arms, two cushions.
    c.rrect(168, 372, 856, 668, 54, SOFA)
    c.rrect(168, 372, 856, 470, 54, SOFA_LIGHT)
    c.rrect(128, 486, 252, 724, 48, SOFA_DARK)
    c.rrect(772, 486, 896, 724, 48, SOFA_DARK)
    c.rect(252, 640, 772, 724, SOFA_DARK)
    for x in (220, 780):
        c.rect(x, 724, x + 26, 772, HOLE)
    # Right cushion survives, tilted; left cushion has exploded.
    c.poly([(548, 560), (768, 528), (780, 646), (556, 668)], CUSHION)
    c.poly([(252, 548), (476, 540), (484, 664), (256, 668)], CUSHION_TORN)
    c.ellipse(366, 602, 92, 44, HOLE)
    c.ellipse(366, 596, 74, 34, (52, 34, 24))
    c.ellipse(292, 606, 40, 30, HOLE)
    c.cloud(292, 566, 36)
    # Torn fabric flaps around the hole.
    c.poly([(292, 566), (340, 596), (296, 612)], CUSHION)
    c.poly([(436, 560), (398, 600), (446, 618)], CUSHION)
    c.poly([(340, 640), (372, 606), (404, 642)], CUSHION)

    # Fluff everywhere: erupting from the hole, drifting, piled up.
    for cx, cy, r in ((366, 540, 62), (300, 500, 44), (448, 496, 48),
                      (366, 452, 40), (238, 430, 34), (520, 430, 36),
                      (640, 470, 30), (760, 420, 38), (852, 520, 34),
                      (170, 580, 40), (880, 650, 44), (140, 720, 52),
                      (250, 800, 58), (790, 810, 62), (900, 780, 48),
                      (120, 880, 56), (880, 900, 60), (330, 905, 46),
                      (700, 920, 50), (512, 955, 54), (200, 300, 28),
                      (700, 300, 26), (820, 250, 30)):
        c.cloud(cx, cy, r)

    # The accused, sitting very upright and very proud.
    c.stroke(668, 800, 790, 880, 54, DOG_DARK)          # tail, thumping
    c.ellipse(512, 730, 196, 205, DOG)                  # body
    c.ellipse(512, 762, 118, 158, DOG_CREAM)            # chest
    c.ellipse(356, 856, 92, 66, DOG)                    # haunches
    c.ellipse(668, 856, 92, 66, DOG)
    c.rrect(424, 742, 486, 918, 30, DOG)                # front legs
    c.rrect(538, 742, 600, 918, 30, DOG)
    c.ellipse(455, 928, 52, 26, DOG_CREAM)              # paws
    c.ellipse(569, 928, 52, 26, DOG_CREAM)
    for x in (438, 458, 552, 572):
        c.stroke(x, 914, x, 936, 6, DOG_DARK)
    c.ellipse(372, 452, 58, 128, DOG_DARK)              # floppy ears
    c.ellipse(652, 452, 58, 128, DOG_DARK)
    c.circle(512, 428, 152, DOG)                        # head
    c.ellipse(512, 510, 92, 66, DOG_CREAM)              # muzzle
    c.ellipse(512, 478, 34, 24, NOSE)                   # nose
    c.stroke(512, 500, 512, 528, 8, INK)
    c.arc(486, 516, 28, 0.3, 1.9, 8, INK)               # innocent smile
    c.arc(538, 516, 28, 1.2, 2.8, 8, INK)
    # Eyes sliding sideways, brows raised to the ceiling.
    for cx in (448, 576):
        c.ellipse(cx, 416, 30, 34, WHITE)
        c.circle(cx - 13, 420, 14, INK)
        c.circle(cx - 17, 414, 5, WHITE)
    c.arc(448, 372, 40, 3.5, 5.9, 11, DOG_DARK)
    c.arc(576, 372, 40, 3.5, 5.9, 11, DOG_DARK)
    # Collar and tag, plus the incriminating tufts.
    c.arc(512, 548, 104, 0.35, 2.79, 30, COLLAR)
    c.circle(512, 640, 24, TAG)
    c.circle(512, 640, 11, CUSHION)
    c.cloud(512, 272, 46)
    c.cloud(604, 540, 30)
    c.cloud(408, 896, 34)
    c.cloud(636, 872, 38)

    # The denial, in writing.
    c.poly([(742, 196), (668, 330), (800, 238)], WHITE)
    c.rrect(566, 56, 982, 244, 42, WHITE)
    for i, line in enumerate(("IT WASN'T", "ME.")):
        scale = 7
        x = 774 - c.text_width(line, scale) // 2
        c.text(x, 88 + i * 72, line, scale, INK)


def png_bytes(c):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += c.px[y * stride:(y + 1) * stride]

    def chunk(kind, data):
        body = kind + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 6)) +
            chunk(b"IEND", b""))


def main():
    canvas = Canvas()
    draw(canvas)
    os.makedirs("/output", exist_ok=True)
    fd = os.open("/output/entry.png", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    with os.fdopen(fd, "wb") as fh:
        fh.write(png_bytes(canvas))


if __name__ == "__main__":
    main()
