"""Chai Uncle - animated comedy Shorts for Kerala to Germany (own cartoon character, drawn in chai_uncle.html).
Scripts: chai_episodes.json. Only episodes with "approved": true (the user's OK) are ever posted.

python tools/kerala/chai_uncle.py make sunday            -> clipping/kerala/chai-uncle/sunday.mp4
python tools/kerala/chai_uncle.py stills sunday 1 5 9    -> test pictures at those seconds
python tools/kerala/chai_uncle.py run                    -> make + schedule the next approved episode (GitHub, chai.yml)
python tools/kerala/chai_uncle.py test                   -> make the next unposted episode, never upload
python tools/kerala/chai_uncle.py status
"""
import asyncio
import datetime as dt
import hashlib
import json
import subprocess
import sys
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "clipping" / "kerala" / "chai-uncle"
FPS, SR = 25, 48000
VOICES = {"uncle": ("ml-IN-MidhunNeural", "-4%", "-14Hz"), "girl": ("ml-IN-SobhanaNeural", "+8%", "+12Hz")}

EPISODES = {e["id"]: e for e in json.loads((HERE / "chai_episodes.json").read_text(encoding="utf-8"))["episodes"]}


async def _say(line, path):
    import edge_tts
    v, rate, pitch = VOICES[line["who"]]
    await edge_tts.Communicate(line.get("say") or line["ml"], v, rate=rate, pitch=pitch).save(str(path))


def load(path):
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True)
    a = np.frombuffer(r.stdout, np.float32).copy()
    loud = np.where(np.abs(a) > .012)[0]
    return a[max(0, loud[0] - 1500): loud[-1] + 4000]


def prepare(name):
    ep, work = EPISODES[name], OUT / name
    work.mkdir(parents=True, exist_ok=True)

    async def allv():
        await asyncio.gather(*[_say(l, f) for l, f in zip(ep["lines"], files) if not f.exists() or not f.stat().st_size])
    files = [work / f"v{i}-{hashlib.md5((l['who'] + (l.get('say') or l['ml'])).encode()).hexdigest()[:8]}.mp3" for i, l in enumerate(ep["lines"])]
    asyncio.run(allv())
    t, lines, clips = .35, [], []
    for i, l in enumerate(ep["lines"]):
        a = load(files[i])
        d = len(a) / SR
        lines.append(dict(l, start=0 if i == 0 else round(t - .12, 3), end=round(t + d + .22, 3)))
        clips.append((t, a))
        t += d + .34
    lines[-1]["end"] = t = t + 1.0
    card, dur = t, t + 2.6
    n = int(dur * SR)
    voice = np.zeros(n, np.float32)
    for s, a in clips:
        i = int(s * SR); voice[i:i + len(a)] += a[: n - i]
    voice *= .8 / np.abs(voice).max()
    h = SR // FPS
    env = np.array([np.sqrt(np.mean(voice[i:i + h] ** 2)) for i in range(0, n - h, h)])
    env = np.clip(env / (np.percentile(env, 93) + 1e-6), 0, 1)
    # own background tune (plucked notes) + door rattle, so there is no copyrighted music
    mus, rng = np.zeros(n, np.float32), np.random.default_rng(4)
    notes, step = [57, 60, 64, 60, 62, 65, 69, 65, 55, 59, 62, 59, 57, 60, 64, 69], .29
    for k in range(int(dur / step)):
        f = 440 * 2 ** ((notes[k % 16] - 69) / 12); x = np.arange(int(.5 * SR)) / SR
        s = np.sin(2 * np.pi * f * x) * np.exp(-9 * x) + .35 * np.sin(4 * np.pi * f * x) * np.exp(-14 * x)
        i = int(k * step * SR); mus[i:i + len(s)] += s[: n - i] * .055
    for k in range(9 if ep["lines"][0]["pose"] in ("pull", "knock") else 0):
        i = int((.05 + k * .21) * SR); x = np.arange(int(.09 * SR)) / SR
        mus[i:i + len(x)] += (rng.normal(size=len(x)) * .10 + np.sin(2 * np.pi * 95 * x) * .22) * np.exp(-45 * x)
    mix = np.clip(voice + mus * np.minimum(1, (dur - np.arange(n) / SR) / .5), -1, 1)
    with wave.open(str(work / "mix.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32000).astype(np.int16).tobytes())
    data = {k: ep[k] for k in ("hook", "score", "scoreNote", "cta", "place", "prop")} | dict(lines=lines, env=[round(float(e), 3) for e in env], fps=FPS, card=card, runAt=ep.get("run_after", 9), dur=dur)
    (work / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data, work


def frames(data, times, sink):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:  # noqa: BLE001 - no bundled browser: use the installed Chrome
            b = p.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        pg.goto((HERE / "chai_uncle.html").as_uri())
        pg.evaluate("d=>{D=d}", data)
        for t in times:
            pg.evaluate("t=>draw(t)", t)
            sink(t, pg.screenshot(type="jpeg", quality=93))
        b.close()


def make(name):
    data, work = prepare(name)
    n, parts = int(data["dur"] * FPS), 5

    def part(k):
        a, z = n * k // parts, n * (k + 1) // parts
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                               "-crf", "18", "-pix_fmt", "yuv420p", str(work / f"p{k}.mp4")], stdin=subprocess.PIPE)
        frames(data, [i / FPS for i in range(a, z)], lambda t, j: ff.stdin.write(j))
        ff.stdin.close()
        if ff.wait():
            raise RuntimeError(f"part {k} failed")
    with ThreadPoolExecutor(parts) as ex:
        list(ex.map(part, range(parts)))
    (work / "list.txt").write_text("".join(f"file 'p{k}.mp4'\n" for k in range(parts)))
    out = OUT / f"{name}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-i", str(work / "list.txt"), "-i", str(work / "mix.wav"), "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                    "-af", "loudnorm=I=-15:TP=-1.5", "-ar", "48000", "-shortest", "-movflags", "+faststart", str(out)], check=True)
    print("made", out, round(data["dur"], 1), "s")


def todo(state, approved=True):
    return [e for e in EPISODES.values() if f"chai-uncle-{e['id']}" not in state["uploaded"] and (e.get("approved") is True or not approved)]


def slot(state):
    """Next 17:30 Berlin at least 45 minutes away on a day without a Chai Uncle video."""
    import kerala_post as kp
    now = dt.datetime.now(kp.BERLIN)
    taken = {dt.datetime.fromisoformat(v["publish_at"]).date() for k, v in state["uploaded"].items() if k.startswith("chai-uncle-")}
    day = now.date()
    while day in taken or dt.datetime.combine(day, dt.time(17, 30), kp.BERLIN) < now + dt.timedelta(minutes=45):
        day += dt.timedelta(days=1)
    return dt.datetime.combine(day, dt.time(17, 30), kp.BERLIN)


def run():
    import kerala_post as kp
    from googleapiclient.http import MediaFileUpload
    state = kp.load_state()
    left = todo(state)
    if not left:
        kp.log("[chai] no approved script left - nothing posted")
        return
    ep, when = left[0], slot(state)
    if (when.date() - dt.datetime.now(kp.BERLIN).date()).days > 1:  # one video a day, never a pile
        kp.log("[chai] tomorrow is already planned - nothing to do")
        return
    make(ep["id"])
    yt = kp.youtube()
    vid = kp.on_channel(yt, ep["title"])
    if not vid:
        desc = ep["desc"] + "\n\nChai Uncle is an original cartoon character. The voices are AI-generated.\n\n#MalayaliInGermany #GermanyMalayalam #MalayalamComedy"
        vid = yt.videos().insert(part="snippet,status", body={
            "snippet": {"title": ep["title"], "description": desc, "tags": ["malayalam comedy", "chai uncle", *ep.get("tags", []), *kp.BASE_TAGS],
                        "categoryId": "23", "defaultLanguage": "ml", "defaultAudioLanguage": "ml"},
            "status": {"privacyStatus": "private", "publishAt": when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}},
            media_body=MediaFileUpload(str(OUT / f"{ep['id']}.mp4"), mimetype="video/mp4", resumable=True)).execute()["id"]
    state["uploaded"][f"chai-uncle-{ep['id']}"] = {"id": vid, "publish_at": when.isoformat(), "title": ep["title"], "commented": True}
    kp.save_state(state)
    kp.log(f"[chai] {ep['id']} -> https://youtube.com/shorts/{vid} public {when:%a %d %b %H:%M} Berlin, {len(left) - 1} approved left")


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    if sys.argv[1] == "make":
        make(sys.argv[2])
    elif sys.argv[1] == "run":
        run()
    elif sys.argv[1] == "test":
        import kerala_post as kp
        ep = (todo(kp.load_state(), approved=False) or list(EPISODES.values()))[0]
        make(ep["id"])
        kp.log(f"[chai] test video {ep['id']} made, not uploaded")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(OUT / f"{ep['id']}.mp4"), "-vf", "fps=1/3,scale=300:-1,tile=6x1", "-frames:v", "1", str(OUT / "test.webp")], check=True)
    elif sys.argv[1] == "status":
        import kerala_post as kp
        up = kp.load_state()["uploaded"]
        for e in EPISODES.values():
            v = up.get(f"chai-uncle-{e['id']}")
            print(e["id"], "|", ("posted/scheduled " + v["publish_at"][:16]) if v else ("approved" if e.get("approved") else "WAITS FOR APPROVAL"))
    else:
        d, w = prepare(sys.argv[2])
        print(json.dumps([(l["pose"], l["start"], round(l["end"], 2)) for l in d["lines"]]), d["card"], d["dur"])
        frames(d, [float(x) for x in sys.argv[3:]] or [(l["start"] + l["end"]) / 2 for l in d["lines"]] + [d["card"] + 1], lambda t, j: (w / f"still-{t:05.2f}.jpg").write_bytes(j))
