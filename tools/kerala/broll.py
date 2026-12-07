"""Real-life background footage for Kerala to Germany Shorts.

fetch(queries, seconds, workdir, ai_pick) -> (bg_video_path or None, credits)
- Pexels videos when PEXELS_API_KEY is set (best quality, free key at pexels.com/api), else Wikimedia Commons videos
  (free licences: CC0 / CC BY / CC BY-SA / public domain, credited in the description).
- An AI check keeps only clips that really match the topic and are safe (no war, accidents, news of violence, logos).
- Each clip is cut to ~5 s, cropped to 9:16 1080x1920, darkened a little so the text stays readable, then joined.
"""
import os
import random
import re
import subprocess
import time
from pathlib import Path

import requests

UA = {"User-Agent": "KeralaToGermanyShorts/1.0 (github.com/vicecitydropsclips393-cloud/trendpulse)"}
OK_LICENCES = re.compile(r"cc0|public domain|cc by(-sa)? [234]\.0|cc by(-sa)?$|pdm", re.I)
SEG = 5.0


def _pexels(q: str, key: str) -> list[dict]:
    r = requests.get("https://api.pexels.com/videos/search", headers={"Authorization": key}, timeout=30,
                     params={"query": q, "orientation": "portrait", "per_page": 8, "size": "medium"})
    out = []
    for v in r.json().get("videos", []):
        files = sorted([f for f in v.get("video_files", []) if f.get("width") and f.get("height") and f["height"] >= 960],
                       key=lambda f: f["height"])
        if files:
            out.append({"title": (v.get("url", "").rstrip("/").split("/")[-1] or q).replace("-", " "), "url": files[0]["link"],
                        "credit": f"{v.get('user', {}).get('name', 'Pexels')} (Pexels)", "dur": v.get("duration", 10)})
    return out


def _commons(q: str) -> list[dict]:
    r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
        "action": "query", "format": "json", "generator": "search", "gsrsearch": f"filetype:video {q}", "gsrnamespace": 6,
        "gsrlimit": 10, "prop": "imageinfo", "iiprop": "url|size|extmetadata"}).json()
    out = []
    for p in ((r.get("query") or {}).get("pages") or {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        em = ii.get("extmetadata") or {}
        lic = (em.get("LicenseShortName") or {}).get("value", "")
        if not (ii.get("url") and ii.get("width", 0) >= 640 and ii.get("size", 0) < 60e6 and OK_LICENCES.search(lic)):
            continue
        artist = re.sub(r"<[^>]+>", "", (em.get("Artist") or {}).get("value", "")).strip()[:60] or "Wikimedia Commons"
        out.append({"title": p["title"][5:].rsplit(".", 1)[0], "url": ii["url"],
                    "credit": f"\"{p['title'][5:]}\" by {artist}, {lic}, via Wikimedia Commons", "dur": 20})
    return out


def fetch(queries: list[str], seconds: float, work: Path, ai_pick=None) -> tuple[str | None, list[str]]:
    key = os.environ.get("PEXELS_API_KEY")
    cands: list[dict] = []
    for q in [q for q in queries if isinstance(q, str) and q.strip()][:5]:
        try:
            found = _pexels(q, key) if key else _commons(q)
            for c in found:
                c["query"] = q
            cands += found
        except Exception as e:  # noqa: BLE001 - footage is a bonus, never fatal
            print(f"broll search failed for {q!r}: {str(e)[:100]}")
    seen = set()
    cands = [c for c in cands if not (c["url"] in seen or seen.add(c["url"]))]
    if ai_pick and cands:
        try:  # keep only on-topic, safe clips
            keep = ai_pick([f"{i}: {c['title']} (searched: {c['query']})" for i, c in enumerate(cands)])
            cands = [cands[i] for i in keep if 0 <= i < len(cands)]
        except Exception as e:  # noqa: BLE001
            print(f"broll AI filter failed ({str(e)[:80]}) - using search order")
            cands = cands[:4]
    need = max(2, min(6, int(seconds / SEG) + 1))
    work.mkdir(parents=True, exist_ok=True)
    parts, credits = [], []
    deadline = time.time() + 240  # never hold up the video for more than ~4 minutes
    for c in cands:
        if len(parts) >= need or time.time() > deadline:
            break
        raw = work / f"raw{len(parts)}"
        seg = work / f"seg{len(parts)}.mp4"
        try:
            for attempt in range(3):  # Wikimedia answers 429 to fast downloads: wait and retry politely
                if parts or attempt:
                    time.sleep(4 + attempt * 8)
                with requests.get(c["url"], headers=UA, timeout=90, stream=True) as r:
                    if r.status_code == 429:
                        time.sleep(int(r.headers.get("Retry-After", "0") or 0))
                        continue
                    r.raise_for_status()
                    with open(raw, "wb") as f:
                        for b in r.iter_content(1 << 20):
                            f.write(b)
                    break
            if not raw.exists():
                raise RuntimeError("rate-limited")
            start = max(0.0, random.uniform(0, max(0.0, float(c.get("dur", 10)) - SEG - 1)))
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.2f}", "-i", str(raw), "-t", f"{SEG}", "-an",
                            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,"
                                   "eq=brightness=-0.06:saturation=1.05,setsar=1",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", str(seg)],
                           check=True, timeout=180)
            if seg.exists() and seg.stat().st_size > 50_000:
                parts.append(seg)
                credits.append(c["credit"])
        except Exception as e:  # noqa: BLE001
            print(f"broll clip skipped ({c['title'][:40]}): {str(e)[:100]}")
        finally:
            raw.unlink(missing_ok=True)
    if len(parts) < 2:
        return None, []
    lst = work / "parts.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    bg = work / "broll.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(bg)],
                   check=True, cwd=str(work))
    for p in parts:
        p.unlink(missing_ok=True)
    return str(bg), credits
