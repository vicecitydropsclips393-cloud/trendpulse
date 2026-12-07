"""Render a vertical YouTube Short (1080x1920, 30fps) from a scene list, then mux a soft beat.
Usage: python3 make_short.py <spec.json> <out.mp4>"""
import json, math, subprocess, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
F = "/usr/share/fonts/opentype/inter/"
def font(name, size): return ImageFont.truetype(F + name, size)
BLACK = lambda s: font("InterDisplay-Black.otf", s)
XB = lambda s: font("Inter-ExtraBold.otf", s)
SYM = lambda s: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", s)

NAVY, INK = (8, 14, 30), (5, 8, 15)
YEL, RED, GRN, WHT, MUT = (255, 206, 0), (226, 64, 56), (51, 196, 111), (255, 255, 255), (170, 182, 210)
FLAG = [(255, 153, 51), (255, 255, 255), (19, 136, 8), (20, 20, 20), (221, 0, 0), (255, 206, 0)]

spec = json.load(open(sys.argv[1])); OUT = sys.argv[2]
DUR = spec["duration"]; N = int(DUR * FPS)
logo = Image.open(spec["logo"]).convert("RGBA").resize((300, 300)) if spec.get("logo") else None
if logo:
    m = Image.new("L", logo.size, 0); ImageDraw.Draw(m).ellipse((0, 0, 299, 299), fill=255); logo.putalpha(m)

def ease(x): x = max(0, min(1, x)); return 1 - (1 - x) ** 3
def wrap(d, text, f, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= maxw or not cur: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

# ---------- background ----------
bg = Image.new("RGB", (W, H), NAVY)
gd = ImageDraw.Draw(bg)
for y in range(H):
    k = y / H; c = tuple(int(NAVY[i] * (1 - k) + INK[i] * k) for i in range(3)); gd.line([(0, y), (W, y)], fill=c)
glow = Image.new("RGB", (W, H), (0, 0, 0)); ImageDraw.Draw(glow).ellipse((-200, 300, 1280, 1500), fill=(40, 60, 120)); glow = glow.filter(ImageFilter.GaussianBlur(220))
bg = Image.blend(bg, Image.eval(glow, lambda v: v), 0.35)

# real-life footage behind everything (spec["bg_video"], made by tools/kerala/broll.py), else the animated gradient
BGV = None
if spec.get("bg_video"):
    BGV = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-stream_loop", "-1", "-i", spec["bg_video"], "-t", str(DUR),
                            "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    # darker band behind the text area + soft top/bottom fade so captions stay readable on any footage
    SHADE = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sd = ImageDraw.Draw(SHADE)
    for y in range(H):
        k = abs(y - H * 0.42) / (H * 0.58)
        sd.line([(0, y), (W, y)], fill=(5, 8, 15, int(150 - 60 * min(1, k) + (70 if y < 200 or y > H - 260 else 0))))
_last_bg = [None]

def frame_bg(t):
    if BGV:
        raw = BGV.stdout.read(W * H * 3)
        if len(raw) == W * H * 3:
            _last_bg[0] = Image.frombytes("RGB", (W, H), raw)
        im = (_last_bg[0] or bg).copy().convert("RGBA"); im.alpha_composite(SHADE); im = im.convert("RGB")
        d = ImageDraw.Draw(im, "RGBA")
    else:
        im = bg.copy(); d = ImageDraw.Draw(im, "RGBA")
        off = (t * 60) % 240  # slow drifting flag stripes
        for i in range(-2, 12):
            x = i * 240 - off
            d.polygon([(x, H), (x + 60, H), (x + 60 + 700, 0), (x + 700, 0)], fill=FLAG[i % 6] + (10,))
    # top bar
    d.rectangle((0, 0, W, 150), fill=(5, 8, 15, 230))
    for i, c in enumerate(FLAG): d.rectangle((60 + i * 22, 62, 60 + i * 22 + 20, 88), fill=c)
    d.text((210, 75), "KERALA TO GERMANY", font=XB(40), fill=WHT, anchor="lm")
    # progress bar
    d.rectangle((0, 150, W, 160), fill=(255, 255, 255, 30)); d.rectangle((0, 150, int(W * t / DUR), 160), fill=YEL)
    return im

def text_layer(lines, y, size, color, stroke=0):
    """Pre-render centered lines onto a transparent full-frame layer."""
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    for i, (txt, col) in enumerate(lines):
        f = BLACK(size) if isinstance(size, int) else size
        d.text((W // 2, y + i * int(f.size * 1.12)), txt, font=f, fill=col or color, anchor="mt", stroke_width=stroke, stroke_fill=(0, 0, 0))
    return lay

def paste(im, lay, a, dy=0):
    if a <= 0: return
    l = lay if a >= 1 else Image.eval(lay.getchannel("A"), lambda v: int(v * a))
    if a < 1: tmp = lay.copy(); tmp.putalpha(l); l = tmp
    im.alpha_composite(l, (0, int(dy)))

# ---------- scene drawers ----------
def scene_stop(im, t, s):
    d = ImageDraw.Draw(im); cx, cy, r = W // 2, 640, 250
    k = ease(t / 0.4); shake = math.sin(t * 60) * 18 * max(0, 1 - t / 0.6)
    rr = r * (0.6 + 0.4 * k)
    pts = [(cx + shake + rr * math.cos(math.pi / 8 + i * math.pi / 4), cy + rr * math.sin(math.pi / 8 + i * math.pi / 4)) for i in range(8)]
    d.polygon(pts, fill=RED, outline=WHT, width=12)
    if k > 0.6: d.text((cx + shake, cy), "STOP", font=BLACK(int(150 * k)), fill=WHT, anchor="mm")
    paste(im, s["_l1"], ease((t - 0.4) / 0.4), 30 * (1 - ease((t - 0.4) / 0.4)))

def scene_flags(im, t, s):
    d = ImageDraw.Draw(im)
    for i, word in enumerate(s["items"]):
        y = 420 + i * 260; st = i * 1.2; a = ease((t - st) / 0.4)
        if a <= 0: continue
        f = BLACK(92); w = d.textlength(word, font=f)
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
        ld.rounded_rectangle((W / 2 - w / 2 - 40, y - 30, W / 2 + w / 2 + 40, y + 120), 26, fill=(30, 40, 70, 235))
        ld.text((W / 2, y + 45), word, font=f, fill=WHT, anchor="mm")
        sk = ease((t - st - 1.0) / 0.5)  # strike-through
        if sk > 0: ld.line((W / 2 - w / 2 - 30, y + 45, W / 2 - w / 2 - 30 + (w + 60) * sk, y + 45), fill=RED, width=16)
        paste(im, lay, a, 40 * (1 - a))
    a = ease((t - 3.4) / 0.5)
    if a > 0:
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
        ld.rounded_rectangle((W / 2 - 330, 960, W / 2 + 330, 1090), 30, fill=RED)
        ld.text((W / 2, 1025), "RED FLAG!", font=BLACK(84), fill=WHT, anchor="mm")
        paste(im, lay, a, 30 * (1 - a))

def scene_site(im, t, s):
    paste(im, s["_l1"], ease(t / 0.4), 30 * (1 - ease(t / 0.4)))
    a = ease((t - 0.5) / 0.5)
    if a > 0:
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
        ld.rounded_rectangle((70, 520, W - 70, 720), 34, fill=WHT)
        ld.text((W / 2, 620), s["site"], font=BLACK(70), fill=(10, 20, 40), anchor="mm")
        paste(im, lay, a, 40 * (1 - a))
    for i, chip in enumerate(s["chips"]):
        a = ease((t - 1.5 - i * 0.5) / 0.4)
        if a <= 0: continue
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay); y = 790 + i * 120
        ld.text((W / 2 - 250, y), "✓", font=SYM(78), fill=GRN, anchor="lm"); ld.text((W / 2 - 160, y), chip, font=BLACK(70), fill=WHT, anchor="lm")
        paste(im, lay, a, 0)

def scene_lines(im, t, s):
    sh = math.sin(t * 55) * 16 * max(0, 1 - t / 0.7) if s.get("shake") else 0
    gap = s.get("stagger", 0.9)
    for i, lay in enumerate(s["_ls"]):
        a = ease((t - i * gap) / 0.45)
        if a <= 0: continue
        if sh: im.alpha_composite(lay, (int(sh), int(40 * (1 - a)))) if a >= 1 else paste(im, lay, a, 40 * (1 - a))
        else: paste(im, lay, a, 40 * (1 - a))
    if s.get("tick"):
        a = ease((t - 2.2) / 0.4)
        if a > 0:
            d = ImageDraw.Draw(im); cx, cy, r = W // 2, 1010, int(95 * (0.7 + 0.3 * a))
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GRN); d.text((cx, cy + 4), "✓", font=SYM(int(120 * a) + 1), fill=WHT, anchor="mm")

def scene_end(im, t, s):
    for i, lay in enumerate(s["_ls"]):
        a = ease((t - i * 0.7) / 0.45); paste(im, lay, a, 40 * (1 - a))
    a = ease((t - 2.0) / 0.5)
    if a > 0 and logo:
        im.alpha_composite(logo, (W // 2 - 150, int(900 + 30 * (1 - a))))
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
        ld.rounded_rectangle((W / 2 - 260, 1240, W / 2 + 260, 1350), 55, fill=RED)
        ld.text((W / 2, 1295), "FOLLOW", font=BLACK(64), fill=WHT, anchor="mm")
        paste(im, lay, a)

def scene_list(im, t, s):
    if "_l1" in s: paste(im, s["_l1"], ease(t / 0.4), 30 * (1 - ease(t / 0.4)))
    n = len(s["items"]); dur = s["end"] - s["start"]; step = (dur * 0.75) / n
    for i, it in enumerate(s["items"]):
        a = ease((t - 0.3 - i * step) / 0.35)
        if a <= 0: continue
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay); y = s.get("y", 520) + i * 150
        ld.rounded_rectangle((120, y - 58, W - 120, y + 58), 30, fill=(30, 40, 70, 235))
        ld.ellipse((150, y - 40, 230, y + 40), fill=YEL); ld.text((190, y + 2), str(i + 1), font=BLACK(56), fill=(10, 14, 30), anchor="mm")
        ld.text((270, y + 2), it, font=BLACK(68), fill=WHT, anchor="lm")
        paste(im, lay, a, 0)
    if s.get("footer"):
        a = ease((t - 0.3 - n * step) / 0.4)
        if a > 0:
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay); y = s.get("y", 520) + n * 150 + 30
            ld.text((W / 2, y), s["footer"], font=BLACK(60), fill=YEL, anchor="mt"); paste(im, lay, a, 20 * (1 - a))

DRAW = {"list": scene_list, "stop": scene_stop, "flags": scene_flags, "site": scene_site, "lines": scene_lines, "end": scene_end}

# pre-render static layers
for s in spec["scenes"]:
    if "line1" in s:
        dd = ImageDraw.Draw(Image.new("RGB", (1, 1))); f1 = BLACK(s.get("line1_size", 76))
        s["_l1"] = text_layer([(x, YEL) for x in wrap(dd, s["line1"], f1, W - 140)], s.get("line1_y", 960), f1.size, YEL)
    if "lines" in s:
        s["_ls"] = []; y = s.get("y", 470)
        for ln in s["lines"]:
            f = BLACK(ln.get("size", 96)); dd = ImageDraw.Draw(Image.new("RGB", (1, 1)))
            wl = wrap(dd, ln["t"], f, W - 140)
            s["_ls"].append(text_layer([(x, tuple(ln["c"]) if "c" in ln else WHT) for x in wl], y, f.size, WHT)); y += int(f.size * 1.15) * len(wl) + 40

# ---------- captions (chunked, active word highlighted) ----------
CAPF = BLACK(66)
def caption(im, t):
    for c in spec["captions"]:
        if c["start"] <= t < c["end"]:
            words = c["text"].split(); n = len(words); span = c["end"] - c["start"]
            idx = min(n - 1, int((t - c["start"]) / span * n))
            d = ImageDraw.Draw(im); y = CAPY
            if "_chunks" not in c:  # greedy chunks that fit the screen width
                c["_chunks"], cur = [], []
                for k, w in enumerate(words):
                    if cur and (d.textlength(" ".join(words[j] for j in cur + [k]), font=CAPF) > W - 150 or len(cur) >= 4): c["_chunks"].append(cur); cur = []
                    cur.append(k)
                if cur: c["_chunks"].append(cur)
            ch = next(cc for cc in c["_chunks"] if idx in cc); ws = [words[k] for k in ch]
            total = d.textlength(" ".join(ws), font=CAPF); x = W / 2 - total / 2
            for j, w in enumerate(ws):
                active = ch[j] == idx
                d.text((x, y), w, font=CAPF, fill=YEL if active else WHT, stroke_width=8, stroke_fill=(0, 0, 0))
                x += d.textlength(w + " ", font=CAPF)
            return

# ---------- presenter (Meera) ----------
PRES = None
if spec.get("presenter"):
    import wave, numpy as np
    sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
    from presenter import Presenter, PhotoPresenter
    PRES = PhotoPresenter(spec["presenter"]) if isinstance(spec["presenter"], str) else Presenter()
    with wave.open(spec["voice"]) as w:
        sr = w.getframerate(); a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
        if w.getnchannels() > 1: a = a.reshape(-1, w.getnchannels()).mean(1)
    hop = sr // FPS; env = np.array([np.sqrt(np.mean(a[i*hop:(i+1)*hop] ** 2)) if (i+1)*hop <= len(a) else 0 for i in range(N)])
    env = env / (np.percentile(env[env > 0], 95) if (env > 0).any() else 1)
    sm = np.convolve(env, [0.25, 0.5, 0.25], mode="same")
    LEVELS = [0 if v < 0.08 else 1 if v < 0.3 else 2 if v < 0.6 else 3 for v in sm]
    SCALE, CX, CY = 0.72, int(W * 0.14), 26   # content scaled to 72%, shifted
    CAPY = 1040
else:
    CAPY = 1500

# ---------- render ----------
ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                       "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", OUT + ".video.mp4"], stdin=subprocess.PIPE)
for i in range(N):
    t = i / FPS; im = frame_bg(t).convert("RGBA")
    tgt = Image.new("RGBA", (W, H), (0, 0, 0, 0)) if PRES else im
    for s in spec["scenes"]:
        if s["start"] <= t < s["end"]: DRAW[s["type"]](tgt, t - s["start"], s)
    if PRES:
        sc = tgt.resize((int(W * SCALE), int(H * SCALE)), Image.BILINEAR)
        im.alpha_composite(sc, (CX, 165), (0, 202))
        lv = LEVELS[i]; fr, bob = PRES.frame(t, lv, lv > 0)
        photo = isinstance(spec["presenter"], str)
        im.alpha_composite(fr, ((W - fr.width) // 2, (1120 if photo else H - fr.height + 40) + bob))
        d = ImageDraw.Draw(im, "RGBA"); ly = 1135 if photo else H - 92
        d.rounded_rectangle((W // 2 - 130, ly, W // 2 + 130, ly + 52), 26, fill=(5, 8, 15, 215))
        d.text((W // 2, ly + 26), "MEERA · AI", font=XB(30), fill=YEL, anchor="mm")
    caption(im, t)
    ff.stdin.write(im.convert("RGB").tobytes())
    if i in spec.get("stills", []): im.convert("RGB").save(OUT + f".still{i}.jpg", quality=80)
ff.stdin.close(); ff.wait()
if BGV: BGV.kill()

# soft beat: low kick every 0.5s + quiet pad, kept low so a voiceover sits on top
beat = (f"aevalsrc='0.35*sin(2*PI*55*t)*exp(-12*mod(t,0.5))+0.05*sin(2*PI*220*t)*sin(2*PI*0.25*t)+0.04*sin(2*PI*329.6*t)*sin(2*PI*0.25*t)':s=44100:d={DUR}")
if spec.get("voice"):
    args = ["-i", OUT + ".video.mp4", "-i", spec["voice"], "-f", "lavfi", "-i", beat]
    fc = (f"[1:a]aresample=44100,volume=1.5,apad[v];[2:a]afade=t=in:d=1,afade=t=out:st={DUR-1.5}:d=1.5,volume=0.18[b];"
          f"[v][b]amix=inputs=2:duration=longest:normalize=0,atrim=0:{DUR},alimiter=limit=0.95[a]")
else:
    args = ["-i", OUT + ".video.mp4", "-f", "lavfi", "-i", beat]
    fc = f"[1:a]afade=t=in:d=1,afade=t=out:st={DUR-1.5}:d=1.5,volume=0.6[a]"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args,
                "-filter_complex", fc, "-map", "0:v", "-map", "[a]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", OUT], check=True)
subprocess.run(["rm", "-f", OUT + ".video.mp4"])
print("done", OUT)
