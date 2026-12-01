"""Meera — an original illustrated Malayali presenter for Kerala to Germany Shorts.
Drawn with shapes at 2x and downsampled; mouth and eyes are separate sprites so they can animate."""
from PIL import Image, ImageDraw, ImageFilter
import math

S = 2                      # supersampling
SZ = 820                   # final sprite size (square)
C = SZ * S

SKIN, SKIN_D, SKIN_L = (170, 112, 78), (138, 86, 58), (178, 119, 84)
HAIR, HAIR_L = (22, 16, 14), (48, 36, 30)
KASAVU, KASAVU_D, GOLD, GOLD_D = (246, 240, 226), (222, 214, 196), (214, 168, 60), (168, 122, 30)
LIP, LIP_D, MOUTH, TEETH = (150, 62, 66), (112, 40, 44), (70, 22, 28), (246, 242, 236)
KAJAL, IRIS, BINDI, JASMINE = (18, 12, 10), (52, 30, 20), (176, 30, 40), (252, 252, 246)

def P(*xy): return [v * S for v in xy]

FACE = (410, 330)  # face centre (final px)
FW, FH = 138, 172  # half width/height of the face

def base():
    im = Image.new("RGBA", (C, C), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    cx, cy = FACE
    # hair behind head + falling to shoulders
    d.ellipse(P(cx - 175, cy - 205, cx + 175, cy + 150), fill=HAIR)
    d.polygon(P(cx - 175, cy - 20, cx - 205, cy + 330, cx - 120, cy + 380, cx - 100, cy + 120), fill=HAIR)
    d.polygon(P(cx + 175, cy - 20, cx + 205, cy + 330, cx + 120, cy + 380, cx + 100, cy + 120), fill=HAIR)
    # jasmine string on the right side of the hair
    for i in range(9):
        a = -0.2 + i * 0.16; x = cx + 150 * math.cos(a) - 2; y = cy - 40 + i * 34
        d.ellipse(P(x - 13, y - 13, x + 13, y + 13), fill=JASMINE, outline=(220, 220, 205), width=S)
        d.ellipse(P(x - 4, y - 4, x + 4, y + 4), fill=(240, 236, 200))
    # body: kasavu top
    d.rounded_rectangle(P(cx - 290, cy + 250, cx + 290, SZ + 60), radius=150 * S, fill=KASAVU)
    d.polygon(P(cx - 290, cy + 330, cx - 120, cy + 250, cx + 120, cy + 250, cx + 290, cy + 330, cx + 290, SZ, cx - 290, SZ), fill=KASAVU)
    # neckline
    d.ellipse(P(cx - 92, cy + 200, cx + 92, cy + 330), fill=SKIN)
    d.rectangle(P(cx - 50, cy + 120, cx + 50, cy + 260), fill=SKIN)
    d.rectangle(P(cx - 50, cy + 150, cx + 50, cy + 175), fill=SKIN_D)  # chin shadow on neck
    # saree pallu across the left shoulder with gold kasavu border
    d.polygon(P(cx + 60, cy + 250, cx + 290, cy + 320, cx + 290, SZ, cx + 40, SZ), fill=KASAVU_D)
    for off, col, w in ((0, GOLD, 22), (34, GOLD_D, 6), (-30, GOLD_D, 6)):
        d.line(P(cx + 70 + off, cy + 250, cx + 10 + off, SZ), fill=col, width=w * S)
    d.line(P(cx - 290, SZ - 40, cx + 290, SZ - 40), fill=GOLD, width=18 * S)
    # gold chain + pendant
    d.arc(P(cx - 88, cy + 150, cx + 88, cy + 330), 20, 160, fill=GOLD, width=7 * S)
    d.ellipse(P(cx - 16, cy + 318, cx + 16, cy + 356), fill=GOLD, outline=GOLD_D, width=2 * S)
    d.ellipse(P(cx - 6, cy + 330, cx + 6, cy + 342), fill=(190, 40, 50))
    # ears + jhumka earrings
    for sx in (-1, 1):
        ex = cx + sx * (FW - 2)
        d.ellipse(P(ex - 22, cy - 22, ex + 22, cy + 38), fill=SKIN_D)
        d.line(P(ex, cy + 36, ex, cy + 62), fill=GOLD, width=4 * S)
        d.pieslice(P(ex - 24, cy + 56, ex + 24, cy + 104), 180, 360, fill=GOLD, outline=GOLD_D, width=2 * S)
        for k in range(5): d.ellipse(P(ex - 22 + k * 11 - 3, cy + 82, ex - 22 + k * 11 + 3, cy + 88), fill=GOLD_D)
    # face
    d.ellipse(P(cx - FW, cy - FH, cx + FW, cy + FH), fill=SKIN)
    d.chord(P(cx - FW, cy - FH, cx + FW, cy + FH), 20, 160, fill=SKIN)  # jaw
    d.ellipse(P(cx - FW + 20, cy - FH + 10, cx + FW - 40, cy + FH - 60), fill=SKIN_L)
    d.ellipse(P(cx - FW + 6, cy - FH + 4, cx + FW - 6, cy + FH - 4), outline=SKIN_D, width=3 * S)
    # blush
    for sx in (-1, 1): d.ellipse(P(cx + sx * 78 - 30, cy + 38, cx + sx * 78 + 30, cy + 62), fill=(196, 110, 92))
    # hair front: centre parting, sweeping both sides
    d.chord(P(cx - 150, cy - 215, cx + 150, cy + 10), 180, 360, fill=HAIR)
    d.polygon(P(cx - 6, cy - 190, cx - 150, cy - 70, cx - 145, cy + 30, cx - 115, cy - 80), fill=HAIR)
    d.polygon(P(cx + 6, cy - 190, cx + 150, cy - 70, cx + 145, cy + 30, cx + 115, cy - 80), fill=HAIR)
    d.line(P(cx, cy - 205, cx, cy - 120), fill=(150, 40, 45), width=5 * S)  # sindoor-free parting line in hair shade
    d.line(P(cx, cy - 205, cx, cy - 120), fill=HAIR_L, width=3 * S)
    # eyebrows
    for sx in (-1, 1):
        d.arc(P(cx + sx * 55 - 42, cy - 70, cx + sx * 55 + 42, cy - 22), 200, 340, fill=HAIR, width=6 * S)
    # nose
    d.line(P(cx + 4, cy - 10, cx - 4, cy + 48), fill=SKIN_D, width=4 * S)
    d.arc(P(cx - 20, cy + 36, cx + 20, cy + 62), 20, 160, fill=SKIN_D, width=4 * S)
    # bindi
    d.ellipse(P(cx - 8, cy - 62, cx + 8, cy - 46), fill=BINDI)
    return im

def eyes(open_):
    im = Image.new("RGBA", (C, C), (0, 0, 0, 0)); d = ImageDraw.Draw(im); cx, cy = FACE
    for sx in (-1, 1):
        ex, ey = cx + sx * 55, cy - 6
        if open_:
            d.ellipse(P(ex - 34, ey - 17, ex + 34, ey + 17), fill=(250, 247, 242))
            d.ellipse(P(ex - 15, ey - 16, ex + 15, ey + 16), fill=IRIS)
            d.ellipse(P(ex - 7, ey - 8, ex + 7, ey + 8), fill=(10, 6, 5))
            d.ellipse(P(ex + 2, ey - 10, ex + 9, ey - 3), fill=(255, 255, 255))
            d.arc(P(ex - 36, ey - 20, ex + 36, ey + 20), 190, 350, fill=KAJAL, width=7 * S)   # kajal top
            d.arc(P(ex - 34, ey - 18, ex + 34, ey + 18), 20, 160, fill=KAJAL, width=3 * S)    # kajal bottom
            d.line(P(ex + sx * 34, ey - 4, ex + sx * 46, ey - 12), fill=KAJAL, width=5 * S)  # wing
        else:
            d.arc(P(ex - 34, ey - 14, ex + 34, ey + 14), 20, 160, fill=KAJAL, width=6 * S)
            d.line(P(ex + sx * 34, ey, ex + sx * 44, ey - 6), fill=KAJAL, width=4 * S)
    return im

def mouth(level):
    """0 closed smile, 1 slightly open, 2 open, 3 wide."""
    im = Image.new("RGBA", (C, C), (0, 0, 0, 0)); d = ImageDraw.Draw(im); cx, cy = FACE; my = cy + 92
    if level == 0:
        d.arc(P(cx - 36, my - 20, cx + 36, my + 14), 15, 165, fill=LIP_D, width=7 * S)
        d.chord(P(cx - 30, my - 4, cx + 30, my + 16), 0, 180, fill=LIP)
    else:
        h = (8, 20, 32)[level - 1]; w = (30, 36, 42)[level - 1]
        d.ellipse(P(cx - w - 6, my - h // 2 - 8, cx + w + 6, my + h // 2 + 10), fill=LIP)
        d.ellipse(P(cx - w, my - h // 2, cx + w, my + h // 2 + 2), fill=MOUTH)
        if level >= 2: d.chord(P(cx - w + 6, my - h // 2, cx + w - 6, my - h // 2 + 14), 180, 360, fill=TEETH)
    return im

def down(im): return im.resize((SZ, SZ), Image.LANCZOS)

class Presenter:
    def __init__(self):
        b = base(); glow = Image.new("RGBA", (C, C), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse(P(60, 80, 760, 780), fill=(63, 208, 232, 70)); glow = glow.filter(ImageFilter.GaussianBlur(60 * S))
        self.glow = down(glow); self.base = down(b)
        self.eyes = {True: down(eyes(True)), False: down(eyes(False))}
        self.mouths = [down(mouth(i)) for i in range(4)]
    def frame(self, t, level, speaking):
        blink = (t % 3.7) < 0.13 or (t % 11.3) < 0.1
        im = self.base.copy(); im.alpha_composite(self.eyes[not blink]); im.alpha_composite(self.mouths[level])
        bob = (math.sin(t * 7.5) * 5 * min(1, level / 2) if speaking else 0) + math.sin(t * 1.4) * 3
        tilt = math.sin(t * 0.9) * 1.6 + (math.sin(t * 3.1) * 1.2 if speaking else 0)
        im = im.rotate(tilt, resample=Image.BICUBIC, center=(FACE[0], FACE[1] + 300))
        out = self.glow.copy(); out.alpha_composite(im, (0, 0)); return out, int(bob)

if __name__ == "__main__":
    p = Presenter(); sheet = Image.new("RGB", (SZ * 4, SZ), (12, 18, 34))
    for i in range(4):
        fr, _ = p.frame(1.0 + i * 0.01, i, True); sheet.paste(fr, (i * SZ, 0), fr)
    sheet.resize((SZ * 2, SZ // 2)).save("presenter-preview.jpg", quality=88)
    print("ok")

class PhotoPresenter:
    """Realistic AI host photo as a card: slow push-in, light breathing bob, a ring and sound bars that follow the voice."""
    def __init__(self, path, w=540, h=640):
        from PIL import ImageOps
        src = Image.open(path).convert("RGB")
        self.src = ImageOps.fit(src, (int(w * 1.12), int(h * 1.12)), centering=(0.5, 0.35))
        self.w, self.h = w, h
        m = Image.new("L", (w, h), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), 48, fill=255)
        self.mask = m
    def frame(self, t, level, speaking):
        w, h = self.w, self.h
        z = 1.0 + 0.035 * (0.5 + 0.5 * math.sin(t * 0.35))        # slow push-in / out
        cw, ch = int(w * 1.12 / z * 0.95), int(h * 1.12 / z * 0.95)
        ox = (self.src.width - cw) // 2 + int(6 * math.sin(t * 0.5)); oy = (self.src.height - ch) // 2 + int(4 * math.sin(t * 0.4))
        img = self.src.crop((ox, oy, ox + cw, oy + ch)).resize((w, h), Image.BICUBIC).convert("RGBA"); img.putalpha(self.mask)
        pad = 40; out = Image.new("RGBA", (w + pad * 2, h + pad * 2 + 70), (0, 0, 0, 0)); d = ImageDraw.Draw(out)
        glow = 70 + int(150 * min(1, level / 3)) if speaking else 60
        g = Image.new("RGBA", out.size, (0, 0, 0, 0)); ImageDraw.Draw(g).rounded_rectangle((pad - 14, pad - 14, pad + w + 14, pad + h + 14), 60, fill=(255, 206, 0, glow))
        out.alpha_composite(g.filter(ImageFilter.GaussianBlur(16)))
        d.rounded_rectangle((pad - 6, pad - 6, pad + w + 6, pad + h + 6), 54, outline=(255, 206, 0), width=6)
        out.alpha_composite(img, (pad, pad))
        # sound bars under the card
        cx, by = out.width // 2, pad + h + 42
        for k in range(-7, 8):
            amp = (level / 3) * (0.45 + 0.55 * abs(math.sin(t * 9 + k * 1.3))) if speaking else 0.08
            bh = int(6 + 44 * amp); d.rounded_rectangle((cx + k * 18 - 5, by - bh // 2, cx + k * 18 + 5, by + bh // 2), 5, fill=(255, 206, 0))
        bob = int(math.sin(t * 1.3) * 3)
        return out, bob
