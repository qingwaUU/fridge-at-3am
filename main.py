#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M.

Procedural PIL drawing: inside a fridge at night, the food is living its
secret night life. The pickles' poker game is the focal joke on the middle
shelf; the milk stands guard at the door with a flashlight; the cake on the
top shelf pretends it was never touched (one slice missing); leftovers hold
a meeting behind the table. No text, no external images, fully deterministic.
"""
import os

from PIL import Image, ImageDraw

W = H = 1024
OUT = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"), "entry.png")


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def draw_gradient_bg(d):
    top = (16, 22, 46)
    bottom = (4, 7, 18)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=lerp(top, bottom, y / H))


def glow_layer(size, cx, cy, radius, color, steps=24):
    """Radial glow as a separate RGBA layer."""
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for i in range(steps, 0, -1):
        r = radius * i / steps
        alpha = int(10 + 90 * (1 - i / steps) ** 2)
        ld.ellipse([cx - r, cy - r, cx + r, cy + r],
                   fill=color + (alpha,))
    return layer


def rounded_pickle(d, cx, top, w, h, body, dark, tilt=0):
    """A pickle character: tall rounded body, bumpy skin, dot eyes, arms."""
    x0, y0, x1, y1 = cx - w // 2, top, cx + w // 2, top + h
    d.rounded_rectangle([x0, y0, x1, y1], radius=w // 2, fill=body)
    # bumpy skin dots
    bumps = [(-w // 4, h // 4), (w // 5, h // 3), (-w // 6, h // 2),
             (w // 4, h // 2 + 18), (0, h // 5), (-w // 5, h // 4 * 3)]
    for bx, by in bumps:
        d.ellipse([cx + bx - 7, top + by - 7, cx + bx + 7, top + by + 7],
                  fill=dark)
    # eyes (white + black pupil)
    ey = top + h // 5
    for ex in (-w // 5, w // 5):
        d.ellipse([cx + ex - 13, ey - 14, cx + ex + 13, ey + 14], fill="white")
        d.ellipse([cx + ex - 6, ey - 6, cx + ex + 6, ey + 6], fill="black")
    # little smile
    d.arc([cx - 18, ey + 26, cx + 18, ey + 52], start=15, end=165,
          fill=dark, width=4)
    return (x0, y0, x1, y1)


def pickle_arm(d, cx, cy, dx, dy, color):
    d.line([(cx, cy), (cx + dx, cy + dy)], fill=color, width=9)
    d.ellipse([cx + dx - 8, cy + dy - 8, cx + dx + 8, cy + dy + 8], fill=color)


def draw_card(d, cx, cy, w, h, pip, color, angle=0):
    """A playing card drawn on its own layer so it can be rotated."""
    layer = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    x0, y0 = w // 2, h // 2
    ld.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=8,
                         fill="white", outline=(180, 180, 180), width=2)
    px, py = x0 + w // 2, y0 + h // 2
    if pip == "heart":
        ld.ellipse([px - 16, py - 14, px - 1, py + 2], fill=color)
        ld.ellipse([px + 1, py - 14, px + 16, py + 2], fill=color)
        ld.polygon([(px - 16, py - 2), (px + 16, py - 2), (px, py + 18)],
                   fill=color)
    else:  # spade
        ld.polygon([(px, py - 18), (px - 16, py + 6), (px + 16, py + 6)],
                   fill=color)
        ld.ellipse([px - 15, py - 4, px - 1, py + 10], fill=color)
        ld.ellipse([px + 1, py - 4, px + 15, py + 10], fill=color)
        ld.polygon([(px - 5, py + 8), (px + 5, py + 8), (px + 8, py + 20),
                    (px - 8, py + 20)], fill=color)
    layer = layer.rotate(angle, resample=Image.BICUBIC, center=(px, py))
    return layer


def draw_chip_stack(d, cx, base_y, colors, n=4):
    for i in range(n):
        y = base_y - i * 9
        d.ellipse([cx - 22, y - 8, cx + 22, y + 8], fill=colors[i % len(colors)])
        d.ellipse([cx - 12, y - 4, cx + 12, y + 4], fill="white")
        d.ellipse([cx - 5, y - 2, cx + 5, y + 2], fill=colors[i % len(colors)])


def main():
    img = Image.new("RGB", (W, H), (6, 9, 20))
    d = ImageDraw.Draw(img)
    draw_gradient_bg(d)

    # --- fridge walls: side panels slightly lighter than the back wall ---
    d.polygon([(0, 0), (150, 0), (120, H), (0, H)], fill=(20, 29, 56))
    d.polygon([(W, 0), (W - 150, 0), (W - 120, H), (W, H)], fill=(20, 29, 56))
    # door frame edge on the left (the open door the milk guards)
    d.rectangle([0, 0, 26, H], fill=(38, 46, 72))
    d.rectangle([26, 0, 34, H], fill=(90, 100, 130))

    # --- bulb glow at top centre ---
    _glow = glow_layer((W, H), 512, 78, 330, (255, 214, 130))
    img.paste(_glow, (0, 0), _glow)
    # bulb fixture + bulb
    d.rectangle([472, 0, 552, 26], fill=(70, 76, 96))
    d.rounded_rectangle([486, 26, 538, 74], radius=20, fill=(255, 224, 150))
    d.ellipse([496, 34, 528, 66], fill=(255, 244, 200))

    # --- shelves (thin light-grey bars) ---
    for sy in (308, 596, 872):
        d.rectangle([40, sy, W - 40, sy + 16], fill=(138, 147, 166))
        d.rectangle([40, sy, W - 40, sy + 4], fill=(190, 196, 210))

    # light pooling on the middle shelf
    pool = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pool)
    pd.ellipse([260, 520, 764, 660], fill=(255, 210, 120, 46))
    img.paste(pool, (0, 0), pool)
    d = ImageDraw.Draw(img)

    # ================= TOP SHELF: cake pretending it was never touched =====
    # jam jar the cake hides behind (right of cake, in front)
    d.rounded_rectangle([800, 196, 884, 308], radius=14, fill=(150, 30, 46))
    d.rounded_rectangle([812, 176, 872, 200], radius=8, fill=(210, 190, 90))
    d.ellipse([820, 232, 864, 276], fill=(255, 120, 120))  # jam label blob
    # cake plate
    d.ellipse([560, 282, 800, 314], fill=(200, 205, 215))
    # cake body (white frosting)
    d.rounded_rectangle([580, 218, 780, 292], radius=18, fill=(250, 244, 232))
    d.ellipse([580, 196, 780, 244], fill=(255, 250, 240))
    # frosting drips
    for dx in (596, 640, 690, 740):
        d.rounded_rectangle([dx, 226, dx + 16, 252], radius=8,
                            fill=(255, 250, 240))
    # cherry on top
    d.ellipse([668, 178, 700, 210], fill=(200, 30, 50))
    d.line([(684, 178), (700, 162)], fill=(40, 120, 50), width=4)
    # the missing slice: dark wedge cut out of the cake's right side
    d.polygon([(780, 218), (740, 218), (740, 292), (780, 292)],
              fill=(24, 16, 40))
    d.polygon([(740, 218), (780, 218), (762, 244)], fill=(120, 60, 60))
    # crumbs trailing away from the missing slice
    for cx, cy, r in [(800, 300, 5), (824, 306, 4), (850, 300, 5),
                      (872, 308, 3), (896, 302, 4), (918, 308, 3)]:
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(210, 180, 140))
    # cake's shy eyes peeking over the frosting (the pretence gag)
    for ex in (640, 700):
        d.ellipse([ex - 9, 216 - 9, ex + 9, 216 + 9], fill="white")
        d.ellipse([ex - 4, 216 - 4, ex + 4, 216 + 4], fill="black")

    # small jars on the top shelf, left side
    d.rounded_rectangle([120, 226, 200, 308], radius=10, fill=(90, 140, 90))
    d.rectangle([128, 210, 192, 230], fill=(190, 170, 110))
    d.rounded_rectangle([230, 250, 300, 308], radius=10, fill=(180, 120, 60))
    d.rectangle([238, 234, 292, 252], fill=(120, 90, 60))

    # ============ MIDDLE SHELF BACK: leftovers' meeting (dim, behind) ======
    # A loose ring of tubs, fanned wide so they peek out around the pickles.
    tub_colors = [(170, 90, 110), (90, 140, 170), (140, 150, 90),
                  (170, 130, 80), (110, 110, 170)]
    tub_xs = [272, 356, 452, 574, 668, 752]
    for i, tx in enumerate(tub_xs):
        c = tub_colors[i % len(tub_colors)]
        d.rounded_rectangle([tx - 34, 512, tx + 34, 592], radius=12, fill=c)
        d.rounded_rectangle([tx - 40, 498, tx + 40, 520], radius=10,
                            fill=tuple(min(255, v + 40) for v in c))
        # tiny lid knob
        d.ellipse([tx - 8, 498, tx + 8, 512], fill=(230, 230, 230))
    # one tub has a spoon sticking out (the meeting's chairman)
    d.line([(560, 500), (590, 452)], fill=(200, 200, 200), width=7)
    d.ellipse([582, 438, 602, 462], fill=(200, 200, 200))

    # ================= POKER TABLE + PICKLES (the main joke) ===============
    # round table
    d.ellipse([330, 620, 694, 720], fill=(120, 70, 40))
    d.ellipse([344, 626, 680, 706], fill=(146, 88, 50))
    d.rectangle([496, 716, 528, 760], fill=(90, 50, 28))
    # green felt centre
    d.ellipse([380, 636, 644, 700], fill=(30, 110, 70))

    # pickle 1 (left, leaning in toward the table)
    pickle1 = Image.new("RGBA", (200, 260), (0, 0, 0, 0))
    p1 = ImageDraw.Draw(pickle1)
    rounded_pickle(p1, 100, 20, 110, 210, (74, 160, 74), (46, 110, 46))
    pickle1 = pickle1.rotate(-12, resample=Image.BICUBIC, expand=True)
    img.paste(pickle1, (300, 400), pickle1)
    d = ImageDraw.Draw(img)
    # pickle 2 (right, holding two cards up)
    pickle2 = Image.new("RGBA", (200, 260), (0, 0, 0, 0))
    p2 = ImageDraw.Draw(pickle2)
    rounded_pickle(p2, 100, 20, 110, 210, (88, 178, 82), (52, 120, 52))
    pickle2 = pickle2.rotate(10, resample=Image.BICUBIC, expand=True)
    img.paste(pickle2, (620, 398), pickle2)
    d = ImageDraw.Draw(img)
    # pickle 3 (centre back, smaller, watching)
    rounded_pickle(d, 512, 392, 96, 176, (66, 148, 66), (42, 100, 42))
    # arms reaching from the pickles' sides down toward the table
    pickle_arm(d, 428, 576, 34, 44, (46, 110, 46))
    pickle_arm(d, 622, 576, -30, 46, (52, 120, 52))
    pickle_arm(d, 540, 556, 26, 58, (42, 100, 42))

    # cards in pickle 2's raised hand (fanned above the table)
    card_a = draw_card(d, 0, 0, 62, 88, "heart", (200, 40, 50), angle=-18)
    img.paste(card_a, (648, 470), card_a)
    card_b = draw_card(d, 0, 0, 62, 88, "spade", (30, 30, 30), angle=14)
    img.paste(card_b, (688, 478), card_b)
    d = ImageDraw.Draw(img)
    # cards face-down / face-up on the table felt
    card_c = draw_card(d, 0, 0, 56, 80, "heart", (200, 40, 50), angle=8)
    img.paste(card_c, (448, 622), card_c)
    card_d = draw_card(d, 0, 0, 56, 80, "spade", (30, 30, 30), angle=-10)
    img.paste(card_d, (534, 626), card_d)
    d = ImageDraw.Draw(img)
    # poker chip piles on the table
    draw_chip_stack(d, 420, 690, [(200, 40, 50), (40, 90, 200), (220, 180, 40)])
    draw_chip_stack(d, 610, 694, [(40, 90, 200), (220, 180, 40), (200, 40, 50)])
    draw_chip_stack(d, 512, 676, [(30, 30, 30), (200, 40, 50)], n=3)

    # ================= LEFT: milk carton standing guard ====================
    # carton body
    d.polygon([(66, 596), (66, 420), (110, 372), (196, 372), (196, 596)],
              fill=(245, 245, 240))
    d.polygon([(110, 372), (196, 372), (182, 340), (124, 340)],
              fill=(220, 225, 235))
    d.rectangle([124, 318, 182, 344], fill=(40, 90, 190))  # cap
    # blue stripe
    d.rectangle([66, 500, 196, 536], fill=(40, 90, 190))
    d.rectangle([66, 548, 196, 556], fill=(200, 40, 50))
    # alert eyes on the carton
    for ex in (108, 158):
        d.ellipse([ex - 14, 420 - 14, ex + 14, 420 + 14], fill="white")
        d.ellipse([ex - 6, 420 - 6, ex + 6, 420 + 6], fill="black")
    # raised eyebrow lines
    d.line([(94, 398), (122, 392)], fill="black", width=4)
    d.line([(144, 392), (172, 398)], fill="black", width=4)
    # flashlight in its hand, bright beam toward the poker table
    beam = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(beam)
    bd.polygon([(202, 462), (340, 600), (340, 668), (202, 502)],
               fill=(255, 240, 170, 110))
    bd.polygon([(202, 470), (320, 616), (320, 650), (202, 492)],
               fill=(255, 250, 210, 90))
    img.paste(beam, (0, 0), beam)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([182, 456, 226, 496], radius=8, fill=(60, 60, 70))
    d.ellipse([218, 464, 236, 490], fill=(255, 246, 200))
    pickle_arm(d, 190, 520, 14, -30, (245, 245, 240))

    # ================= BOTTOM SHELF: quiet bottles =========================
    # orange juice bottle
    d.rounded_rectangle([700, 760, 780, 872], radius=16, fill=(230, 130, 40))
    d.rectangle([724, 730, 756, 762], fill=(200, 100, 20))
    # ketchup bottle
    d.polygon([(830, 872), (830, 780), (848, 740), (866, 740), (884, 780),
               (884, 872)], fill=(190, 30, 40))
    d.rectangle([848, 724, 866, 742], fill=(220, 220, 220))
    # small jar
    d.rounded_rectangle([560, 800, 640, 872], radius=12, fill=(140, 90, 160))
    d.rectangle([568, 784, 632, 802], fill=(200, 170, 110))
    # a sleepy egg in an egg cup (one more night-life beat, bottom left)
    d.ellipse([180, 830, 260, 872], fill=(240, 240, 235))
    d.rectangle([212, 868, 228, 884], fill=(200, 200, 195))  # cup stem
    d.ellipse([196, 792, 244, 836], fill=(250, 246, 230))
    d.ellipse([206, 806, 220, 820], fill="black")  # closed eye
    d.ellipse([228, 806, 242, 820], fill="black")

    # --- vignette: darken the corners ---
    vig = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig)
    for i in range(18, 0, -1):
        a = int(8 + 150 * (1 - i / 18) ** 2)
        vd.rectangle([0, 0, W, H], outline=(0, 0, 0, a), width=40)
    img.paste(vig, (0, 0), vig)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    img.save(OUT, format="PNG")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
