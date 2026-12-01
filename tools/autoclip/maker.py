"""Turns long videos in clipping/inbox/ into finished vertical clips waiting for your approval.

Steps per video: check permission -> transcribe (Whisper) -> AI picks best moments
(or the loudest action moments if nobody talks) -> cut 1080x1920 clips with captions.
"""

import json
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import requests

from common import CLIPS, IMPORT, INBOX, WORK, config, load_queue, log, now, save_queue

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}


# ---------- permission ----------

def read_permission(folder: Path) -> dict | None:
    """Returns the creator info, or None if permission.txt is missing or not filled in."""
    f = folder / "permission.txt"
    if not f.exists():
        return None
    info = {}
    for line in f.read_text(encoding="utf-8-sig").splitlines():  # -sig: Notepad may add a BOM
        if ":" in line and not line.strip().startswith("#"):
            k, v = line.split(":", 1)
            info[k.strip().lower()] = v.strip()
    placeholders = ("creator name", "where and when")
    if not info.get("creator") or not info.get("proof"):
        return None
    if any(info["creator"].lower().startswith(p) or info["proof"].lower().startswith(p) for p in placeholders):
        return None
    info["campaign_info"] = campaign_from(info)
    return info


def campaign_from(info: dict) -> dict | None:
    """Optional paid-campaign settings from permission.txt (campaign:, hashtags:, mention:, platforms:)."""
    url = info.get("campaign", "")
    if not url.startswith("http"):
        return None
    tags = [t if t.startswith("#") else f"#{t}" for t in re.split(r"[\s,]+", info.get("hashtags", "")) if t]
    platforms = [p.strip().lower() for p in re.split(r"[\s,]+", info.get("platforms", "")) if p.strip()]
    # "note:" = text the campaign requires in every caption (e.g. "Watch KreekCraft on YouTube and Twitch")
    mention = " ".join(filter(None, [info.get("mention", "").strip(), info.get("note", "").strip()]))
    return {"url": url, "hashtags": tags, "mention": mention, "platforms": platforms or None}


def new_videos(q: dict) -> list[tuple[Path, dict]]:
    found = []
    for folder in sorted(p for p in INBOX.iterdir() if p.is_dir() and not p.name.startswith("_")):
        videos = [v for v in sorted(folder.iterdir()) if v.suffix.lower() in VIDEO_EXT]
        if not videos:
            continue
        if folder.name.lower() in [f.lower() for f in config().get("skip_folders", [])]:
            continue  # config "skip_folders": campaigns that hit their clip limit / ended - don't clip them
        perm = read_permission(folder)
        if not perm:
            log(f"SKIPPED {folder.name}: permission.txt missing or not filled in (creator + proof needed).")
            continue
        for v in videos:
            if video_key(v) not in q["processed"]:
                found.append((v, perm))
    # config "make_first": campaign folders to clip before the rest (e.g. ["Lacy"])
    first = [f.lower() for f in config().get("make_first", [])]
    rank = lambda item: first.index(item[0].parent.name.lower()) if item[0].parent.name.lower() in first else len(first)  # noqa: E731
    return sorted(found, key=rank)


def video_key(video: Path) -> str:
    return f"{video.parent.name}/{video.name}"


# ---------- transcribe ----------

def transcribe(video: Path, model_size: str) -> list[dict]:
    out = WORK / f"{video.parent.name}__{video.stem}.segments.json"
    if out.exists():
        return json.loads(out.read_text(encoding="utf-8"))
    from faster_whisper import WhisperModel

    log(f"Transcribing {video.name} (Whisper {model_size})... long videos take a while.")
    data = []
    # CPU only: on this laptop the GPU init (cublas64_12.dll missing) can HANG forever instead of failing,
    # which froze a batch for 2+ hours on 2026-11-20. Set WHISPER_GPU=1 to try the GPU again.
    for device in (("auto", "cpu") if os.environ.get("WHISPER_GPU") else ("cpu",)):
        try:
            model = WhisperModel(model_size, device=device, compute_type="int8")
            segments, _ = model.transcribe(str(video), word_timestamps=True, vad_filter=True)
            data = []
            for seg in segments:
                words = [{"start": w.start, "end": w.end, "word": w.word} for w in (seg.words or [])]
                data.append({"start": seg.start, "end": seg.end, "text": seg.text.strip(), "words": words})
            break
        except RuntimeError as e:
            if device == "cpu":
                raise
            log(f"  GPU not usable ({str(e)[:80]}), using CPU instead.")
    out.write_text(json.dumps(data), encoding="utf-8")
    return data


def duration(video: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True,
    )
    return float(r.stdout.strip())


# ---------- pick moments ----------

GEMINI_MODELS = ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-flash-latest", "gemini-flash-lite-latest"]


def gemini_json(system: str, prompt: str) -> dict:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("Missing GEMINI_API_KEY in .env.local")
    models = ([os.environ["GEMINI_MODEL"]] if os.environ.get("GEMINI_MODEL") else []) + GEMINI_MODELS
    last = ""
    for model in [m for rnd in range(3) for m in dict.fromkeys(models)]:  # 3 rounds: Gemini 503s come in bursts
        if last.endswith(("503", "429")):
            time.sleep(20)
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                json={
                    "systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 8000},
                },
                timeout=120,
            )
            if r.status_code in (401, 403):
                raise RuntimeError(f"Gemini key rejected: {r.text[:200]}")
            if not r.ok:
                last = f"{model}: {r.status_code}"
                continue
            parts = r.json()["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts).strip()
            text = re.sub(r"^```(?:json)?|```$", "", text).strip()
            return json.loads(text)
        except (requests.RequestException, KeyError, json.JSONDecodeError) as e:
            last = f"{model}: {e}"
    raise RuntimeError(f"Gemini failed ({last})")


def gameplay_ok(clip: Path) -> bool | None:
    """Campaign rule check: looks at 4 frames of a finished clip and asks Gemini whether GTA 6 gameplay
    is on screen. True = gameplay shown, False = just chatting/desktop/other game, None = check failed."""
    import base64
    import tempfile
    total = duration(clip) or 30
    parts = [{"text": "These are 4 frames from one vertical short video clip. Is Grand Theft Auto video-game "
                      "gameplay (any GTA game - new releases look like GTA V, that is fine: open-world city, "
                      "driving, shooting, characters walking, the game's map or HUD) visible on screen in at "
                      "least 2 of the frames? A streamer's webcam alone, a desktop, a chat, a countdown "
                      "screen, a video/stream page, or a non-GTA game do NOT count. "
                      'Answer JSON: {"gameplay": true|false, "seen": "few words"}'}]
    with tempfile.TemporaryDirectory() as tmp:
        for k in range(4):
            jpg = Path(tmp) / f"{k}.jpg"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{total * (k + 0.5) / 4:.2f}", "-i", str(clip),
                            "-frames:v", "1", "-vf", "scale=360:-1", str(jpg)], capture_output=True)
            if jpg.exists():
                parts.append({"inline_data": {"mime_type": "image/jpeg",
                                              "data": base64.b64encode(jpg.read_bytes()).decode()}})
    if len(parts) < 3:
        return None
    key = os.environ.get("GEMINI_API_KEY")
    models = ([os.environ["GEMINI_MODEL"]] if os.environ.get("GEMINI_MODEL") else []) + GEMINI_MODELS
    for model in dict.fromkeys(models):
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": key or "", "Content-Type": "application/json"},
                json={"contents": [{"role": "user", "parts": parts}],
                      "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 300}},
                timeout=45)
            if not r.ok:
                continue
            text = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])
            res = json.loads(re.sub(r"^```(?:json)?|```$", "", text.strip()).strip())
            log(f"  gameplay check {clip.name}: {res.get('gameplay')} ({res.get('seen', '')})")
            return bool(res.get("gameplay"))
        except (requests.RequestException, KeyError, IndexError, json.JSONDecodeError):
            continue
    return None


def pick_with_ai(segments: list[dict], cfg: dict, creator: str) -> list[dict]:
    lines = "\n".join(f"[{s['start']:.1f} - {s['end']:.1f}] {s['text']}" for s in segments)[:120000]
    niche = cfg["niche"]
    try:
        from insights import prompt_hint
        audience = prompt_hint()
    except Exception:  # noqa: BLE001
        audience = ""
    system = (f"You are an expert short-form editor for a {niche} clips channel (YouTube Shorts, X). "
              "You pick moments that hook viewers in the first 2 seconds and make sense without context.")
    prompt = f"""Video by {creator}. Transcript with timestamps in seconds:
{lines}

Pick the {cfg['clips_per_video']} best clips. Each clip {cfg['min_seconds']}-{cfg['max_seconds']} seconds,
starting and ending on clean sentence boundaries, no overlaps.
Only pick moments where {creator} is PLAYING GTA 6 or reacting to what happens in the game - skip
chatting about other topics, setup, ads, menus and countdowns. {creator} must be the main focus.
Never pick moments that make {creator} look bad (no drama, insults or "hate farm" angles).

Hook rules (viral-hook-writer): the first 1-3 seconds decide everything. Use a spread of proven angles
across the clips - bold claim, curiosity gap / open loop, result-first, "wait for it" payoff, question,
number + payoff. Spoken-language, no fluff.
What is breaking out THIS WEEK (vidIQ, 2026-11-20: Instagram/TikTok/Shorts outliers 20x-500x their creator's median):
streamer-on-top + gameplay split screen with ONE static text line that names the streamer and the surprise, e.g.
"LACY THOUGHT HE FOUND THE CLUB IN GTA 6 😂", "N3ON WAS AMAZED BY GTA 6 FIGHTING 🤯", "POLICE CHASES IN GTA 6 ARE INSANE 😭",
"YOU CAN GET A REAL JOB IN GTA 6", "IS JASON CHEATING ON LUCIA? 💀". So the hook: streamer name + what happened +
"in GTA 6", 3-8 words, one emoji at most. Strong topics right now: NPC reactions, police chases, crash physics,
bugs/glitches, jobs, Lucia & Jason, the radio. Searches growing fastest: "gta 6 gameplay", "gta 6 secrets", "gta 6 lucia".
Caption rules (caption-and-hashtags): the first line is a second hook (it's all people see before "more"),
then one short line of context, then a question that makes people comment. No hashtags, English only.

{audience}

Return JSON: {{"clips": [{{"start": number, "end": number,
 "title": "under 70 chars, ACTION-FIRST: start with what happens (verb + specific object), add one concrete detail (a number, a price, a pop-culture reference), then '... in GTA 6'; {creator}'s name only at the end or not at all. Our best: 'Stealing an RV in GTA 6 to Play Breaking Bad' (1,047 views), 'GTA 6 Gun Store Run Gets Unhinged Immediately' (716), 'Robbing a Store in GTA 6 for $68' (311). Avoid the weak pattern '{creator} finds/uncovers the ultimate X in GTA 6' (~0 views)",
 "hook": "on-screen hook, 3-6 words, readable on mute",
 "caption": "hook line + context line + comment question, no hashtags",
 "why": "why this will perform"}}]}}"""
    res = gemini_json(system, prompt)
    if isinstance(res, list):  # the AI sometimes answers with the bare list
        return [c for c in res if isinstance(c, dict)]
    return res.get("clips", [])


def pick_by_action(video: Path, cfg: dict) -> list[dict]:
    """No talking? Pick the loudest stretches (explosions, chases, crashes)."""
    import numpy as np

    log("Little speech found - picking the most action-packed (loudest) moments instead.")
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(video), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
        capture_output=True, check=True,
    ).stdout
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    per_sec = audio[: len(audio) // 8000 * 8000].reshape(-1, 8000)
    energy = np.sqrt((per_sec ** 2).mean(axis=1))
    length = int((cfg["min_seconds"] + cfg["max_seconds"]) / 2)
    if len(energy) <= length:
        return [{"start": 0, "end": float(len(energy))}]
    window = np.convolve(energy, np.ones(length), mode="valid")
    clips, taken = [], np.zeros(len(window), bool)
    for start in np.argsort(window)[::-1]:
        if taken[start]:
            continue
        clips.append({"start": float(start), "end": float(start + length)})
        taken[max(0, start - length): start + length] = True
        if len(clips) >= cfg["clips_per_video"]:
            break
    return sorted(clips, key=lambda c: c["start"])


def clean_clips(clips: list[dict], segments: list[dict], total: float, cfg: dict) -> list[dict]:
    """Keep clips in range, snap to word edges, drop overlaps."""
    words = [w for s in segments for w in s.get("words", [])]
    good, last_end = [], -1.0
    for c in sorted(clips, key=lambda c: float(c.get("start", 0))):
        s, e = float(c.get("start", 0)), float(c.get("end", 0))
        inside = [w for w in words if w["end"] > s and w["start"] < e]
        if inside:
            s, e = max(0.0, inside[0]["start"] - 0.15), inside[-1]["end"] + 0.35
        s, e = max(0.0, s), min(total, e)
        if e - s < cfg["min_seconds"] * 0.75 or e - s > cfg["max_seconds"] * 1.25 or s < last_end:
            continue
        good.append({**c, "start": round(s, 2), "end": round(e, 2)})
        last_end = e
    return good


# ---------- captions (ASS: big bold words, current word in yellow) ----------

def ass_time(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"


def ass_escape(t: str) -> str:
    return t.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Arial,84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,3,2,80,80,520,1
Style: Hook,Arial,66,&H00FFFFFF,&H00FFFFFF,&H00000000,&HB4000000,-1,0,0,0,100,100,0,0,3,18,0,8,90,90,260,1
Style: Ad,Arial,46,&H00FFFFFF,&H00FFFFFF,&H00000000,&HB4000000,-1,0,0,0,100,100,0,0,3,10,0,7,50,50,90,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


AD_SECONDS = 3.0


def ad_event(text: str) -> str:
    """Paid-campaign disclosure, top-left for the first seconds (campaigns require it at the start)."""
    return f"Dialogue: 2,{ass_time(0)},{ass_time(AD_SECONDS)},Ad,,0,0,0,,{ass_escape(text)}"


def build_ass(segments: list[dict], start: float, end: float, hook: str, disclosure: str = "") -> str:
    words = [w for s in segments for w in s.get("words", []) if w["end"] > start and w["start"] < end]
    events = [ad_event(disclosure)] if disclosure else []
    if hook:
        events.append(f"Dialogue: 1,{ass_time(0)},{ass_time(3.0)},Hook,,0,0,0,,{ass_escape(hook.upper())}")
    for i in range(0, len(words), 3):
        chunk = words[i:i + 3]
        texts = [ass_escape(w["word"].strip().upper()) for w in chunk]
        next_chunk = words[i + 3]["start"] if i + 3 < len(words) else end
        for j, w in enumerate(chunk):
            a = w["start"] - start
            b = (chunk[j + 1]["start"] if j + 1 < len(chunk) else min(w["end"] + 0.1, next_chunk)) - start
            line = " ".join(r"{\c&H00FFFF&}" + t + r"{\c&HFFFFFF&}" if k == j else t for k, t in enumerate(texts))
            events.append(f"Dialogue: 0,{ass_time(a)},{ass_time(min(b, end - start))},Cap,,0,0,0,,{line}")
    return ASS_HEADER + "\n".join(events) + "\n"


# ---------- cut ----------

def add_disclosure(path: Path, text: str) -> None:
    """Burn the ad disclosure onto an already-finished clip (e.g. from Clips Kitty)."""
    ass = path.with_suffix(".ad.ass")
    ass.write_text(ASS_HEADER + ad_event(text) + "\n", encoding="utf-8")
    tmp = path.with_name(path.stem + ".tmp.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", path.name, "-vf", f"ass={ass.name}",
        "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart", tmp.name,
    ], cwd=path.parent, check=True)
    os.replace(tmp, path)
    ass.unlink(missing_ok=True)


def find_facecam(video: Path, start: float, end: float) -> tuple[int, int, int, int] | None:
    """Find the streamer's face-cam: detect faces in a few frames, return a 9:8 box (x, y, w, h) around them."""
    import cv2

    cap = cv2.VideoCapture(str(video))
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    det = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    faces = []
    for i in range(10):
        cap.set(cv2.CAP_PROP_POS_MSEC, (start + (end - start) * (i + 0.5) / 10) * 1000)
        ok, frame = cap.read()
        if not ok:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        found = det.detectMultiScale(gray, 1.1, 6, minSize=(max(40, W // 40), max(40, W // 40)))
        if len(found):
            faces.append(max(found, key=lambda f: f[2] * f[3]))  # biggest face
    cap.release()
    if len(faces) < 3:
        return None
    fx = sorted(f[0] + f[2] / 2 for f in faces)[len(faces) // 2]
    fy = sorted(f[1] + f[3] / 2 for f in faces)[len(faces) // 2]
    fw = sorted(f[2] for f in faces)[len(faces) // 2]
    w = min(W, int(fw * 3.2)); h = min(H, int(w * 8 / 9)); w = int(h * 9 / 8)
    x = int(min(max(0, fx - w / 2), W - w)); y = int(min(max(0, fy - h * 0.45), H - h))
    return x // 2 * 2, y // 2 * 2, w // 2 * 2, h // 2 * 2


def cut(video: Path, clip: dict, segments: list[dict], out: Path, layout: str, disclosure: str = "",
        facecam: str = "", overlay_text: str = "") -> None:
    ass = out.with_suffix(".ass")
    ass_text = build_ass(segments, clip["start"], clip["end"], clip.get("hook", ""), disclosure)
    if overlay_text:  # campaign-required overlay (e.g. "twitch.tv/creator"), visible for the whole clip
        m = re.search(r"^Style:\s*([^,]+),", ass_text, re.M)
        style = m.group(1).strip() if m else "Default"
        ass_text = ass_text.rstrip("\n") + (
            f"\nDialogue: 5,0:00:00.00,9:59:59.00,{style},,0,0,0,,"
            "{\\an8\\pos(540,1700)\\fs54\\bord5\\shad0\\b1\\c&HFFFFFF&\\3c&H000000&}" + overlay_text + "\n")
    ass.write_text(ass_text, encoding="utf-8")
    if layout == "streamer" and facecam:
        # Fixed face-cam box from permission.txt ("facecam: x,y,w,h" as fractions of the frame):
        # face-cam full width on top (16:9), gameplay centre-crop below.
        fx, fy, fw, fh = [float(v) for v in facecam.split(",")]
        vf = (f"split[a][b];[a]crop=iw*{fw}:ih*{fh}:iw*{fx}:ih*{fy},scale=1080:608:flags=lanczos[top];"
              # gameplay: centre crop, shifted left so the original face-cam box isn't repeated at the edge
              f"[b]crop='min(iw,ih*1080/1312)':ih:'max(0,min((iw-ow)/2,iw*{fx}-ow))':0,"
              "scale=1080:1312:flags=lanczos[bot];[top][bot]vstack")
        layout = "fixed"
    cam = find_facecam(video, clip["start"], clip["end"]) if layout == "streamer" else None
    if layout == "streamer" and not cam:
        log("    no face-cam found in this clip, using full-frame layout")
        layout = "blur"
    if layout == "fixed":
        pass
    elif cam:  # streamer on top half, gameplay on bottom half
        x, y, w, h = cam
        vf = (f"split[a][b];[a]crop={w}:{h}:{x}:{y},scale=1080:960:flags=lanczos[top];"
              "[b]crop='min(iw,ih*9/8)':'min(ih,iw*8/9)',scale=1080:960:flags=lanczos[bot];"
              "[top][bot]vstack")
    elif layout == "blur":
        vf = ("split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
              "boxblur=25:2,eq=brightness=-0.08[bg];[b]scale=1080:-2:flags=lanczos[fg];"
              "[bg][fg]overlay=(W-w)/2:(H-h)/2")
    else:
        vf = "crop='min(iw,ih*9/16)':'min(ih,iw*16/9)',scale=1080:1920:flags=lanczos"
    vf += f",setsar=1,ass={ass.name}"
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-ss", f"{clip['start']:.2f}", "-i", str(video.resolve()),
        "-t", f"{clip['end'] - clip['start']:.2f}", "-vf", vf, "-r", "30",
        "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-maxrate", "8M", "-bufsize", "16M",
        "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", out.name,
    ]
    subprocess.run(cmd, cwd=out.parent, check=True)
    ass.unlink(missing_ok=True)


# ---------- main ----------

def title_from_filename(stem: str) -> str:
    """'gta-6-bridge-chase' -> 'GTA 6 Bridge Chase'."""
    upper = {"gta", "gtavi", "gta6", "gtav", "vi", "npc", "ai", "fps", "pc", "ps5"}
    words = re.sub(r"[-_]+", " ", stem).split()
    return " ".join(w.upper() if w.lower() in upper else w.capitalize() for w in words)[:90]


def clip_record(cid: str, file: str, source: str, perm: dict) -> dict:
    return {
        "id": cid, "file": file, "source": source,
        "creator": perm["creator"], "handle": perm.get("handle", ""), "proof": perm["proof"],
        "campaign": perm.get("campaign_info"),
        "status": "pending", "created": now(), "posted": {},
    }


def queue_add_clip(record: dict) -> None:
    """Re-read the queue before saving, so approvals made on the review page meanwhile are never overwritten."""
    fresh = load_queue()
    fresh["clips"].append(record)
    save_queue(fresh)


def queue_mark_processed(key: str, info: dict) -> None:
    fresh = load_queue()
    fresh["processed"][key] = info
    save_queue(fresh)


def import_exports(q: dict, cfg: dict) -> int:
    """Pick up finished clips exported from Clips Kitty into clipping/import/<creator>/."""
    added = 0
    for folder in sorted(p for p in IMPORT.iterdir() if p.is_dir() and not p.name.startswith("_")):
        clips = [v for v in sorted(folder.iterdir()) if v.suffix.lower() in VIDEO_EXT]
        if not clips:
            continue
        perm = read_permission(folder)
        if not perm:
            log(f"SKIPPED import/{folder.name}: permission.txt missing or not filled in (creator + proof needed).")
            continue
        for src in clips:
            cid = uuid.uuid4().hex[:10]
            dest = CLIPS / f"{cid}{src.suffix.lower()}"
            shutil.move(str(src), dest)
            if perm.get("campaign_info") and cfg["disclosure_on_screen"]:
                add_disclosure(dest, cfg["disclosure"])
            queue_add_clip({
                **clip_record(cid, dest.name, f"Clips Kitty: {folder.name}/{src.name}", perm),
                "start": 0.0, "end": round(duration(dest), 2),
                "title": title_from_filename(src.stem),
                "hook": "", "caption": "", "why": "Made in Clips Kitty",
            })
            added += 1
    if added:
        log(f"Imported {added} clips from Clips Kitty.")
    return added


def make(cfg: dict) -> int:
    q = load_queue()
    imported = import_exports(q, cfg)
    todo = new_videos(q)
    if not todo:
        if not imported:
            log("No new videos in clipping/inbox/ and no Clips Kitty exports in clipping/import/.")
        return imported
    made = imported
    for video, perm in todo:
        log(f"Processing {video_key(video)} (creator: {perm['creator']})")
        try:
            total = duration(video)
            segments = transcribe(video, cfg["whisper_model"])
            spoken = sum(len(s.get("words", [])) for s in segments)
            if spoken >= max(80, total / 6):     # enough talking for the AI to judge
                picks = pick_with_ai(segments, cfg, perm["creator"])
            else:
                picks = pick_by_action(video, cfg)
            picks = clean_clips(picks, segments, total, cfg)
            layout = perm.get("layout", cfg["layout"])
            disclosure = cfg["disclosure"] if perm.get("campaign_info") and cfg["disclosure_on_screen"] else ""
            for n, c in enumerate(picks, 1):
                cid = uuid.uuid4().hex[:10]
                out = CLIPS / f"{cid}.mp4"
                log(f"  cutting clip {n}/{len(picks)} ({c['end'] - c['start']:.0f}s): {c.get('title', '')}")
                cut(video, c, segments, out, layout, disclosure, perm.get("facecam", ""), perm.get("overlay", ""))
                queue_add_clip({
                    **clip_record(cid, out.name, video_key(video), perm),
                    "start": c["start"], "end": c["end"],
                    "title": c.get("title") or f"{cfg['niche']} moment you need to see",
                    "hook": c.get("hook", ""), "caption": c.get("caption", ""), "why": c.get("why", ""),
                })
                made += 1
            queue_mark_processed(video_key(video), {"at": now(), "clips": len(picks)})
            if cfg.get("delete_used_footage", True):  # user rule 2026-11-22: free space once a video is clipped
                try:
                    video.unlink(missing_ok=True)
                except OSError as e:
                    log(f"  could not delete used footage {video.name}: {e}")
        except Exception as e:  # keep going with the next video
            log(f"  FAILED {video_key(video)}: {e}")
    log(f"Made {made} new clips. Open the review page to approve them:  Review-Clips.bat")
    return made
