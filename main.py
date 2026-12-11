#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M. -- pure-stdlib rewrite.

Same scene as the PIL original, drawn with a small software rasterizer
(RGB framebuffer + RGBA layers, scanline polygon/ellipse fills, sprite
rotation, hand-rolled PNG encoder). No third-party imports: only os,
math, struct, zlib. Deterministic: no randomness, no timestamps, no
dict-order dependence.

Scene: inside a fridge at night, the food lives its secret night life.
The pickles' poker game is the focal joke on the middle shelf; the milk
stands guard at the door with a flashlight; the cake on the top shelf
pretends it was never touched (one slice missing); leftovers hold a
meeting behind the table. No text, no external images.
"""
import math
import os
import struct
import zlib

W = H = 1024
OUT = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"), "entry.png")


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Buf:
    """Flat pixel buffer, 3 (RGB) or 4 (RGBA) bytes per pixel.

    Drawing ops *replace* pixels (PIL ImageDraw semantics on an RGBA
    layer: no alpha blending while drawing). Blending happens only in
    composite(), which pastes an RGBA layer onto an RGB base.
    """

    def __init__(self, w, h, ch, fill=(0, 0, 0, 0)):
        self.w = w
        self.h = h
        self.ch = ch
        c = bytes(fill[:ch])
        self.px = bytearray(c * (w * h))

    def _col(self, color):
        c = bytes(color)
        if len(c) < self.ch:
            c = c + b"\xff" * (self.ch - len(c))
        return c

    def span(self, y, x0, x1, color):
        if y < 0 or y >= self.h or x1 < x0:
            return
        x0 = max(x0, 0)
        x1 = min(x1, self.w - 1)
        if x1 < x0:
            return
        n = x1 - x0 + 1
        i = (y * self.w + x0) * self.ch
        self.px[i:i + n * self.ch] = self._col(color) * n

    def rect(self, x0, y0, x1, y1, color):
        for y in range(max(y0, 0), min(y1, self.h - 1) + 1):
            self.span(y, x0, x1, color)

    def ellipse(self, x0, y0, x1, y1, color):
        """Filled ellipse inside bbox [x0,y0,x1,y1] (inclusive, PIL-style)."""
        cx = (x0 + x1) / 2.0
        cy = (y0 + y1) / 2.0
        rx = (x1 - x0) / 2.0
        ry = (y1 - y0) / 2.0
        if rx <= 0 or ry <= 0:
            return
        for y in range(max(y0, 0), min(y1, self.h - 1) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            hw = rx * math.sqrt(1.0 - t * t)
            self.span(y, math.ceil(cx - hw), math.floor(cx + hw), color)

    def disc(self, cx, cy, r, color):
        self.ellipse(cx - r, cy - r, cx + r, cy + r, color)

    def polygon(self, pts, color):
        ys = [p[1] for p in pts]
        y0, y1 = min(ys), max(ys)
        n = len(pts)
        for y in range(max(y0, 0), min(y1, self.h - 1) + 1):
            xs = []
            for i in range(n):
                xa, ya = pts[i]
                xb, yb = pts[(i + 1) % n]
                if ya == yb:
                    continue
                if min(ya, yb) <= y < max(ya, yb):
                    xs.append(xa + (y - ya) * (xb - xa) / (yb - ya))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.span(y, math.ceil(xs[k]), math.floor(xs[k + 1]), color)

    def rounded_rect(self, x0, y0, x1, y1, r, color):
        r = max(0, min(r, (x1 - x0) // 2, (y1 - y0) // 2))
        if r == 0:
            self.rect(x0, y0, x1, y1, color)
            return
        for y in range(max(y0, 0), min(y1, self.h - 1) + 1):
            if y < y0 + r:
                dy = (y0 + r) - y
                dx = r - math.sqrt(r * r - dy * dy)
                self.span(y, math.ceil(x0 + dx), math.floor(x1 - dx), color)
            elif y > y1 - r:
                dy = y - (y1 - r)
                dx = r - math.sqrt(r * r - dy * dy)
                self.span(y, math.ceil(x0 + dx), math.floor(x1 - dx), color)
            else:
                self.span(y, x0, x1, color)

    def thick_line(self, x0, y0, x1, y1, width, color):
        r = width // 2
        length = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(length) + 1)
        for i in range(steps + 1):
            t = i / steps
            self.disc(round(x0 + (x1 - x0) * t),
                      round(y0 + (y1 - y0) * t), r, color)

    def arc(self, x0, y0, x1, y1, start, end, width, color):
        """Arc along an ellipse bbox; angles in degrees, 0 = 3 o'clock,
        increasing clockwise (PIL convention, y axis points down)."""
        cx = (x0 + x1) / 2.0
        cy = (y0 + y1) / 2.0
        rx = (x1 - x0) / 2.0
        ry = (y1 - y0) / 2.0
        r = width // 2
        a = start
        while a <= end:
            t = math.radians(a)
            self.disc(round(cx + rx * math.cos(t)),
                      round(cy + ry * math.sin(t)), r, color)
            a += 1


def composite(base, layer, ox, oy, bbox=None):
    """Alpha-composite RGBA layer onto RGB base at offset (ox, oy).
    bbox is an optional (x0, y0, x1, y1) region in base coordinates; when
    omitted it defaults to the layer's footprint at (ox, oy)."""
    if bbox is None:
        bbox = (ox, oy, ox + layer.w - 1, oy + layer.h - 1)
    x0, y0, x1, y1 = bbox
    for y in range(max(y0, 0), min(y1, base.h - 1) + 1):
        ly = y - oy
        if ly < 0 or ly >= layer.h:
            continue
        for x in range(max(x0, 0), min(x1, base.w - 1) + 1):
            lx = x - ox
            if lx < 0 or lx >= layer.w:
                continue
            li = (ly * layer.w + lx) * 4
            a = layer.px[li + 3]
            if a == 0:
                continue
            bi = (y * base.w + x) * 3
            if a == 255:
                base.px[bi:bi + 3] = layer.px[li:li + 3]
            else:
                inv = 255 - a
                for k in range(3):
                    base.px[bi + k] = (
                        layer.px[li + k] * a + base.px[bi + k] * inv) // 255


def _sample_bilinear(layer, x, y):
    x0 = math.floor(x)
    y0 = math.floor(y)
    fx = x - x0
    fy = y - y0

    def px(ix, iy):
        if 0 <= ix < layer.w and 0 <= iy < layer.h:
            i = (iy * layer.w + ix) * 4
            return (layer.px[i], layer.px[i + 1],
                    layer.px[i + 2], layer.px[i + 3])
        return (0, 0, 0, 0)

    c00 = px(x0, y0)
    c10 = px(x0 + 1, y0)
    c01 = px(x0, y0 + 1)
    c11 = px(x0 + 1, y0 + 1)
    out = []
    for k in range(4):
        v = (c00[k] * (1 - fx) * (1 - fy) + c10[k] * fx * (1 - fy)
             + c01[k] * (1 - fx) * fy + c11[k] * fx * fy)
        out.append(int(v + 0.5))
    return bytes(out)


def rotate(layer, angle_deg, center=None):
    """Rotate an RGBA layer counter-clockwise (PIL convention), expanding
    the canvas so nothing is clipped. Returns the new layer."""
    w, h = layer.w, layer.h
    cx, cy = center if center is not None else (w / 2.0, h / 2.0)
    th = math.radians(angle_deg)
    ct, st = math.cos(th), math.sin(th)

    def fwd(x, y):
        dx, dy = x - cx, y - cy
        return (cx + ct * dx + st * dy, cy - st * dx + ct * dy)

    corners = [fwd(0, 0), fwd(w, 0), fwd(0, h), fwd(w, h)]
    xs = [c[0] for c in corners]
    ys = [c[1] for c in corners]
    nx0 = math.floor(min(xs))
    ny0 = math.floor(min(ys))
    nx1 = math.ceil(max(xs))
    ny1 = math.ceil(max(ys))
    nw, nh = nx1 - nx0, ny1 - ny0
    out = Buf(nw, nh, 4, (0, 0, 0, 0))
    for dy in range(nh):
        for dx in range(nw):
            rx = dx + nx0 - cx
            ry = dy + ny0 - cy
            sx = cx + ct * rx - st * ry
            sy = cy + st * rx + ct * ry
            i = (dy * nw + dx) * 4
            out.px[i:i + 4] = _sample_bilinear(layer, sx, sy)
    return out


def make_glow(cx, cy, radius, color, steps=24):
    """Radial glow as an RGBA layer: concentric ellipses, later (smaller)
    overwriting earlier ones, exactly like the PIL original."""
    layer = Buf(W, H, 4, (0, 0, 0, 0))
    r, g, b = color
    for y in range(max(0, cy - radius), min(H, cy + radius) + 1):
        for x in range(max(0, cx - radius), min(W, cx + radius) + 1):
            d = math.hypot(x - cx, y - cy)
            if d > radius:
                continue
            i = math.ceil(d / radius * steps)
            if i < 1:
                i = 1
            a = int(10 + 90 * (1 - i / steps) ** 2)
            j = (y * W + x) * 4
            layer.px[j:j + 4] = bytes((r, g, b, a))
    return layer


def draw_pickle(buf, cx, top, w, h, body, dark):
    """A pickle character: tall rounded body, bumpy skin, dot eyes, arms."""
    x0, y0, x1, y1 = cx - w // 2, top, cx + w // 2, top + h
    buf.rounded_rect(x0, y0, x1, y1, w // 2, body)
    bumps = [(-w // 4, h // 4), (w // 5, h // 3), (-w // 6, h // 2),
             (w // 4, h // 2 + 18), (0, h // 5), (-w // 5, h // 4 * 3)]
    for bx, by in bumps:
        buf.disc(cx + bx, top + by, 7, dark)
    ey = top + h // 5
    for ex in (-w // 5, w // 5):
        buf.ellipse(cx + ex - 13, ey - 14, cx + ex + 13, ey + 14,
                    (255, 255, 255))
        buf.ellipse(cx + ex - 6, ey - 6, cx + ex + 6, ey + 6, (0, 0, 0))
    buf.arc(cx - 18, ey + 26, cx + 18, ey + 52, 15, 165, 4, dark)


def pickle_arm(buf, cx, cy, dx, dy, color):
    buf.thick_line(cx, cy, cx + dx, cy + dy, 9, color)
    buf.disc(cx + dx, cy + dy, 8, color)


def draw_card(w, h, pip, color, angle=0):
    """A playing card on its own layer, rotated around its centre."""
    layer = Buf(w * 2, h * 2, 4, (0, 0, 0, 0))
    x0, y0 = w // 2, h // 2
    layer.rounded_rect(x0, y0, x0 + w, y0 + h, 8, (180, 180, 180))
    layer.rounded_rect(x0 + 2, y0 + 2, x0 + w - 2, y0 + h - 2, 6,
                       (255, 255, 255))
    px, py = x0 + w // 2, y0 + h // 2
    if pip == "heart":
        layer.ellipse(px - 16, py - 14, px - 1, py + 2, color)
        layer.ellipse(px + 1, py - 14, px + 16, py + 2, color)
        layer.polygon([(px - 16, py - 2), (px + 16, py - 2), (px, py + 18)],
                      color)
    else:  # spade
        layer.polygon([(px, py - 18), (px - 16, py + 6), (px + 16, py + 6)],
                      color)
        layer.ellipse(px - 15, py - 4, px - 1, py + 10, color)
        layer.ellipse(px + 1, py - 4, px + 15, py + 10, color)
        layer.polygon([(px - 5, py + 8), (px + 5, py + 8), (px + 8, py + 20),
                       (px - 8, py + 20)], color)
    return rotate(layer, angle, center=(px, py))


def draw_chip_stack(img, cx, base_y, colors, n=4):
    for i in range(n):
        y = base_y - i * 9
        c = colors[i % len(colors)]
        img.ellipse(cx - 22, y - 8, cx + 22, y + 8, c)
        img.ellipse(cx - 12, y - 4, cx + 12, y + 4, (255, 255, 255))
        img.ellipse(cx - 5, y - 2, cx + 5, y + 2, c)


def encode_png(rgb, w, h):
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += rgb[y * w * 3:(y + 1) * w * 3]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        c += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
        return c

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


def main():
    img = Buf(W, H, 3, (6, 9, 20))
    # vertical gradient background
    for y in range(H):
        c = lerp((16, 22, 46), (4, 7, 18), y / H)
        img.px[y * W * 3:(y + 1) * W * 3] = bytes(c) * W

    # --- fridge walls: side panels slightly lighter than the back wall ---
    img.polygon([(0, 0), (150, 0), (120, H), (0, H)], (20, 29, 56))
    img.polygon([(W, 0), (W - 150, 0), (W - 120, H), (W, H)], (20, 29, 56))
    # door frame edge on the left (the open door the milk guards)
    img.rect(0, 0, 26, H, (38, 46, 72))
    img.rect(26, 0, 34, H, (90, 100, 130))

    # --- bulb glow at top centre ---
    glow = make_glow(512, 78, 330, (255, 214, 130))
    composite(img, glow, 0, 0, (512 - 330, 78 - 330, 512 + 330, 78 + 330))
    # bulb fixture + bulb
    img.rect(472, 0, 552, 26, (70, 76, 96))
    img.rounded_rect(486, 26, 538, 74, 20, (255, 224, 150))
    img.ellipse(496, 34, 528, 66, (255, 244, 200))

    # --- shelves (thin light-grey bars) ---
    for sy in (308, 596, 872):
        img.rect(40, sy, W - 40, sy + 16, (138, 147, 166))
        img.rect(40, sy, W - 40, sy + 4, (190, 196, 210))

    # light pooling on the middle shelf
    pool = Buf(W, H, 4, (0, 0, 0, 0))
    pool.ellipse(260, 520, 764, 660, (255, 210, 120, 46))
    composite(img, pool, 0, 0, (260, 520, 764, 660))

    # ================= TOP SHELF: cake pretending it was never touched =====
    # jam jar the cake hides behind (right of cake, in front)
    img.rounded_rect(800, 196, 884, 308, 14, (150, 30, 46))
    img.rounded_rect(812, 176, 872, 200, 8, (210, 190, 90))
    img.ellipse(820, 232, 864, 276, (255, 120, 120))  # jam label blob
    # cake plate
    img.ellipse(560, 282, 800, 314, (200, 205, 215))
    # cake body (white frosting)
    img.rounded_rect(580, 218, 780, 292, 18, (250, 244, 232))
    img.ellipse(580, 196, 780, 244, (255, 250, 240))
    # frosting drips
    for dx in (596, 640, 690, 740):
        img.rounded_rect(dx, 226, dx + 16, 252, 8, (255, 250, 240))
    # cherry on top
    img.ellipse(668, 178, 700, 210, (200, 30, 50))
    img.thick_line(684, 178, 700, 162, 4, (40, 120, 50))
    # the missing slice: dark wedge cut out of the cake's right side
    img.polygon([(780, 218), (740, 218), (740, 292), (780, 292)],
                (24, 16, 40))
    img.polygon([(740, 218), (780, 218), (762, 244)], (120, 60, 60))
    # crumbs trailing away from the missing slice
    for cx, cy, r in [(800, 300, 5), (824, 306, 4), (850, 300, 5),
                      (872, 308, 3), (896, 302, 4), (918, 308, 3)]:
        img.disc(cx, cy, r, (210, 180, 140))
    # cake's shy eyes peeking over the frosting (the pretence gag)
    for ex in (640, 700):
        img.disc(ex, 216, 9, (255, 255, 255))
        img.disc(ex, 216, 4, (0, 0, 0))

    # small jars on the top shelf, left side
    img.rounded_rect(120, 226, 200, 308, 10, (90, 140, 90))
    img.rect(128, 210, 192, 230, (190, 170, 110))
    img.rounded_rect(230, 250, 300, 308, 10, (180, 120, 60))
    img.rect(238, 234, 292, 252, (120, 90, 60))

    # ============ MIDDLE SHELF BACK: leftovers' meeting (dim, behind) ======
    tub_colors = [(170, 90, 110), (90, 140, 170), (140, 150, 90),
                  (170, 130, 80), (110, 110, 170)]
    tub_xs = [272, 356, 452, 574, 668, 752]
    for i, tx in enumerate(tub_xs):
        c = tub_colors[i % len(tub_colors)]
        img.rounded_rect(tx - 34, 512, tx + 34, 592, 12, c)
        img.rounded_rect(tx - 40, 498, tx + 40, 520, 10,
                         tuple(min(255, v + 40) for v in c))
        img.ellipse(tx - 8, 498, tx + 8, 512, (230, 230, 230))
    # one tub has a spoon sticking out (the meeting's chairman)
    img.thick_line(560, 500, 590, 452, 7, (200, 200, 200))
    img.ellipse(582, 438, 602, 462, (200, 200, 200))

    # ================= POKER TABLE + PICKLES (the main joke) ===============
    # round table
    img.ellipse(330, 620, 694, 720, (120, 70, 40))
    img.ellipse(344, 626, 680, 706, (146, 88, 50))
    img.rect(496, 716, 528, 760, (90, 50, 28))
    # green felt centre
    img.ellipse(380, 636, 644, 700, (30, 110, 70))

    # pickle 1 (left, leaning in toward the table)
    pickle1 = Buf(200, 260, 4, (0, 0, 0, 0))
    draw_pickle(pickle1, 100, 20, 110, 210, (74, 160, 74), (46, 110, 46))
    pickle1 = rotate(pickle1, -12)
    composite(img, pickle1, 300, 400)
    # pickle 2 (right, holding two cards up)
    pickle2 = Buf(200, 260, 4, (0, 0, 0, 0))
    draw_pickle(pickle2, 100, 20, 110, 210, (88, 178, 82), (52, 120, 52))
    pickle2 = rotate(pickle2, 10)
    composite(img, pickle2, 620, 398)
    # pickle 3 (centre back, smaller, watching)
    draw_pickle(img, 512, 392, 96, 176, (66, 148, 66), (42, 100, 42))
    # arms reaching from the pickles' sides down toward the table
    pickle_arm(img, 428, 576, 34, 44, (46, 110, 46))
    pickle_arm(img, 622, 576, -30, 46, (52, 120, 52))
    pickle_arm(img, 540, 556, 26, 58, (42, 100, 42))

    # cards in pickle 2's raised hand (fanned above the table)
    card_a = draw_card(62, 88, "heart", (200, 40, 50), angle=-18)
    composite(img, card_a, 648, 470)
    card_b = draw_card(62, 88, "spade", (30, 30, 30), angle=14)
    composite(img, card_b, 688, 478)
    # cards face-down / face-up on the table felt
    card_c = draw_card(56, 80, "heart", (200, 40, 50), angle=8)
    composite(img, card_c, 448, 622)
    card_d = draw_card(56, 80, "spade", (30, 30, 30), angle=-10)
    composite(img, card_d, 534, 626)
    # poker chip piles on the table
    draw_chip_stack(img, 420, 690, [(200, 40, 50), (40, 90, 200),
                                     (220, 180, 40)])
    draw_chip_stack(img, 610, 694, [(40, 90, 200), (220, 180, 40),
                                     (200, 40, 50)])
    draw_chip_stack(img, 512, 676, [(30, 30, 30), (200, 40, 50)], n=3)

    # ================= LEFT: milk carton standing guard ====================
    # carton body
    img.polygon([(66, 596), (66, 420), (110, 372), (196, 372), (196, 596)],
                (245, 245, 240))
    img.polygon([(110, 372), (196, 372), (182, 340), (124, 340)],
                (220, 225, 235))
    img.rect(124, 318, 182, 344, (40, 90, 190))  # cap
    # blue stripe
    img.rect(66, 500, 196, 536, (40, 90, 190))
    img.rect(66, 548, 196, 556, (200, 40, 50))
    # alert eyes on the carton
    for ex in (108, 158):
        img.disc(ex, 420, 14, (255, 255, 255))
        img.disc(ex, 420, 6, (0, 0, 0))
    # raised eyebrow lines
    img.thick_line(94, 398, 122, 392, 4, (0, 0, 0))
    img.thick_line(144, 392, 172, 398, 4, (0, 0, 0))
    # flashlight in its hand, bright beam toward the poker table
    beam = Buf(W, H, 4, (0, 0, 0, 0))
    beam.polygon([(202, 462), (340, 600), (340, 668), (202, 502)],
                 (255, 240, 170, 110))
    beam.polygon([(202, 470), (320, 616), (320, 650), (202, 492)],
                 (255, 250, 210, 90))
    composite(img, beam, 0, 0, (182, 456, 340, 668))
    img.rounded_rect(182, 456, 226, 496, 8, (60, 60, 70))
    img.ellipse(218, 464, 236, 490, (255, 246, 200))
    pickle_arm(img, 190, 520, 14, -30, (245, 245, 240))

    # ================= BOTTOM SHELF: quiet bottles =========================
    # orange juice bottle
    img.rounded_rect(700, 760, 780, 872, 16, (230, 130, 40))
    img.rect(724, 730, 756, 762, (200, 100, 20))
    # ketchup bottle
    img.polygon([(830, 872), (830, 780), (848, 740), (866, 740), (884, 780),
                 (884, 872)], (190, 30, 40))
    img.rect(848, 724, 866, 742, (220, 220, 220))
    # small jar
    img.rounded_rect(560, 800, 640, 872, 12, (140, 90, 160))
    img.rect(568, 784, 632, 802, (200, 170, 110))
    # a sleepy egg in an egg cup (one more night-life beat, bottom left)
    img.ellipse(180, 830, 260, 872, (240, 240, 235))
    img.rect(212, 868, 228, 884, (200, 200, 195))  # cup stem
    img.ellipse(196, 792, 244, 836, (250, 246, 230))
    img.disc(213, 813, 7, (0, 0, 0))  # closed eye
    img.disc(235, 813, 7, (0, 0, 0))

    # --- vignette: darken the corners ---
    # The PIL original draws the same 40px outline 18 times; ImageDraw
    # replaces pixels, so the final border alpha is the last pass (i=1).
    vig = Buf(W, H, 4, (0, 0, 0, 0))
    va = int(8 + 150 * (1 - 1 / 18) ** 2)
    vig.rect(0, 0, W - 1, 39, (0, 0, 0, va))
    vig.rect(0, H - 40, W - 1, H - 1, (0, 0, 0, va))
    vig.rect(0, 0, 39, H - 1, (0, 0, 0, va))
    vig.rect(W - 40, 0, W - 1, H - 1, (0, 0, 0, va))
    composite(img, vig, 0, 0, (0, 0, W - 1, 39))
    composite(img, vig, 0, 0, (0, H - 40, W - 1, H - 1))
    composite(img, vig, 0, 0, (0, 0, 39, H - 1))
    composite(img, vig, 0, 0, (W - 40, 0, W - 1, H - 1))

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "wb") as f:
        f.write(encode_png(img.px, W, H))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
