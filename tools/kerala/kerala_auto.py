"""Kerala to Germany - automatic Malayalam Shorts (runs in the cloud, GitHub Actions, once a day).

python tools/kerala/kerala_auto.py run      ready-made Shorts first (kerala_post SHORTS), else make + schedule one new Short
python tools/kerala/kerala_auto.py make     only make one (no upload)
python tools/kerala/kerala_auto.py status

A new Short: AI picks a Germany topic (jobs, Ausbildung, nursing, visas, language, study, life) not done before,
writes a Malayalam script in the same scene format as jj/03-videos/build_shorts.py, Piper Malayalam voice,
jj/03-videos/make_short.py renders it (Meera presenter, Manglish captions), then it is scheduled on YouTube for
the next free 15:00 Berlin slot (private + publishAt). State: clipping/kerala_auto.json (+ kerala_state.json slots).
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "trends"))
sys.path.insert(0, str(ROOT / "tools" / "kerala"))
import kerala_post as kp  # noqa: E402

VID = ROOT / "jj" / "03-videos"
BRAND = ROOT / "jj" / "00-brand"
OUT = ROOT / "clipping" / "kerala" / "videos"
AUTO = ROOT / "clipping" / "kerala_auto.json"
VOICE = os.environ.get("KERALA_VOICE", str(ROOT / "clipping" / "kerala" / "ml_IN-arjun-medium.onnx"))
LEAD, GAP, TAIL = 0.3, 0.35, 1.2
TYPES = {"lines", "list", "end", "stop"}

EVERGREEN = [
    "Ausbildung salary while training", "Nursing in Germany for Kerala nurses", "Opportunity Card (Chancenkarte) points",
    "Blocked account amount", "German A1 to B2 how long", "Goethe vs telc exam", "Recognition of Indian degree (Anerkennung)",
    "Rent and WG rooms in Germany", "Health insurance for students", "Part-time job rules for students (140 days)",
    "Fake agent scams", "Cost of living Germany vs Kerala", "Indian food and groceries in Germany", "Winter tips",
    "Bank account and Anmeldung first week", "EU Blue Card salary limits", "Family reunion visa", "German work culture",
    "Public transport Deutschlandticket", "Taxes and net salary", "Free university tuition", "Useful German words",
]

SYSTEM = """You write Malayalam YouTube Shorts for the channel 'Kerala to Germany' (Malayalis moving to Germany).
Tone: friendly elder brother/sister, simple spoken Malayalam (Malayalam script), English words for technical terms.
LIGHT MALAYALAM (most important for watch time): write exactly how young Malayalis TALK to a friend on WhatsApp voice
notes - everyday colloquial Malayalam, never bookish or news-reader Malayalam. Use common spoken forms ('aanu' -> 'aa',
'cheyyanam', 'kittum', 'alle?', 'scene aanu', 'pwoli', 'sheri', 'ketto') and keep everyday English words in English
written in Malayalam script (salary, job, visa, room, train, apply, simple, tension). No Sanskrit-heavy or formal words
(e.g. say 'sambalam' -> 'salary', 'apekshikkuka' -> 'apply cheyyuka', 'yathra' -> 'travel'). Every spoken line max
10-12 words, one idea per line, warm and a bit fun, like you are smiling. Ask the viewer small questions ('ningalkkariyamo?',
'nokkikko') so they stay till the end.
Facts must be well known and stable (official rules from make-it-in-germany.com / Federal Employment Agency);
never invent numbers you are not sure of; if a number changes yearly say 'around' or skip it. No scams, no promises.
VIRALITY (going-viral skill): goal = SAVE + SHARE. Malayalis save practical Germany info and send it to the friend or
family member who is planning to go - so every Short is a small, finite, numbered system ('3 documents', '4 steps')
that the viewer wants to keep, with a high-arousal hook in scene 1 (a surprising money/time fact, a costly mistake,
'agent-nu paisa kodukkalle', 'almost nobody tells you this'). Promise the most useful point up front and keep it for
the LAST content scene ('avasanathe point aanu ettavum important'). The end scene has ONE action only:
'SAVE CHEYYU' (for checklists/steps) or 'SHARE CHEYYU – Germany plan ulla friend-nu' (for warnings/myths)."""


def ai_json(system: str, prompt: str) -> dict:
    import trends
    trends.load_env()
    return trends.ai_json(system, prompt)


def log(msg: str) -> None:
    kp.log("[auto] " + msg)


def load() -> dict:
    try:
        return json.loads(AUTO.read_text(encoding="utf-8"))
    except Exception:
        return {"videos": []}


def save(s: dict) -> None:
    AUTO.parent.mkdir(parents=True, exist_ok=True)
    AUTO.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")


def examples() -> str:
    src = (VID / "build_shorts.py").read_text(encoding="utf-8")
    return src[src.index("SHORTS = {"):src.index("\ndef synth")][:7000]


def news() -> list[str]:
    import requests
    out = []
    for q in ("Germany visa India", "Germany jobs Indians", "Germany nurses Kerala", "Germany students India"):
        try:
            x = requests.get("https://news.google.com/rss/search", params={"q": q + " when:7d", "hl": "en-IN", "gl": "IN",
                             "ceid": "IN:en"}, timeout=20).text
            out += re.findall(r"<item><title>(.*?)</title>", x)[:4]
        except Exception:
            pass
    return out[:14]


def analyse(s: dict) -> list[dict]:
    """Once a day: the most-watched Malayalam Germany videos of the last 3 weeks on YouTube (what works right now)."""
    a = s.get("analysis") or {}
    if a.get("at", 0) > dt.datetime.now().timestamp() - 20 * 3600:
        return a.get("top", [])
    yt = kp.youtube()
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=21)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids = []
    for q in ("germany malayalam", "germany malayali", "ജർമ്മനി", "ausbildung malayalam", "germany nursing malayalam"):
        try:
            r = yt.search().list(part="id", q=q, type="video", order="viewCount", publishedAfter=since, relevanceLanguage="ml",
                                 regionCode="IN", maxResults=15).execute()
            ids += [x["id"]["videoId"] for x in r.get("items", [])]
        except Exception as e:  # noqa: BLE001
            log(f"analysis search failed: {str(e)[:120]}")
    top = []
    for i in range(0, len(set(ids)), 50):
        chunk = list(dict.fromkeys(ids))[i:i + 50]
        r = yt.videos().list(part="snippet,statistics,contentDetails", id=",".join(chunk)).execute()
        for v in r.get("items", []):
            top.append({"title": v["snippet"]["title"][:100], "channel": v["snippet"]["channelTitle"],
                        "views": int(v["statistics"].get("viewCount", 0)), "id": v["id"],
                        "short": "PT1M" not in v["contentDetails"].get("duration", "") and "H" not in v["contentDetails"].get("duration", "")})
    ml = re.compile(r"[ഀ-ൿ]|malayal|kerala|mallu", re.I)  # Malayalam script or Malayali words only
    germ = re.compile(r"germany|german|ജർമ്മ|ജർമ|ausbildung|deutsch|europe|യൂറോപ്", re.I)
    top = [x for x in top if ml.search(x["title"] + " " + x["channel"]) and germ.search(x["title"] + " " + x["channel"])]
    top = sorted(top, key=lambda x: -x["views"])[:25]
    s["analysis"] = {"at": dt.datetime.now().timestamp(), "top": top}
    save(s)
    log(f"analysis: {len(top)} top Malayalam Germany videos, best: {top[0]['title'] if top else '-'}")
    return top


def write(s: dict) -> dict:
    done = [v["topic"] for v in s["videos"] if v.get("topic")] + [x["title"] for x in kp.SHORTS]
    sc = ai_json(SYSTEM, f"""Pick ONE topic for today's Short and write it.
Topics already done (do NOT repeat): {json.dumps(done[-60:], ensure_ascii=False)}
Evergreen ideas: {json.dumps(EVERGREEN)}
This week's news (use only if clearly useful for Malayalis): {json.dumps(news(), ensure_ascii=False)}
WHAT GETS VIEWS RIGHT NOW (most-watched Malayalam Germany videos, last 3 weeks - learn their topics and hook style,
never copy titles): {json.dumps([f"{x['views']} views: {x['title']}" for x in analyse(s)[:15]], ensure_ascii=False)}

Format = exactly like these existing Shorts (scene dict, Malayalam line spoken by the voice, Manglish caption):
{examples()}

Rules: 4-6 scenes, 20-35 seconds total spoken. Scene 1 = THE HOOK, it decides if people keep watching: on screen
max 6 words, spoken line under 3 seconds, the most surprising word first (a money number, a costly mistake, a
'nobody tells you' secret or a direct question to the viewer), with "shake": true. Then a curiosity line in scene 2
('pakshe oru problem und...'). Title must start with the same hook.
Last scene type "end" with ONE CTA: SAVE CHEYYU or SHARE CHEYYU (see virality rules). Allowed scene types: lines, list, end, stop.
On-screen text = short CAPS Manglish (max ~22 chars per line). Malayalam line = Malayalam script only, short sentences.
Return JSON: {{"topic": "short English topic", "title": "YouTube title, Manglish hook + English keyword + #shorts, max 90 chars",
 "desc": "2 lines Manglish + English keywords", "tags": ["5-8 tags"],
 "broll": ["3-4 short ENGLISH search terms for REAL-LIFE background footage that matches the scenes, concrete places/things,
           e.g. 'Frankfurt train station', 'German supermarket', 'hospital corridor', 'Kerala backwaters', 'airport departure'"],
 "scenes": [{{"scene": {{...scene dict...}}, "ml": "Malayalam line", "cap": "Manglish caption"}}]}}""")
    scenes = [x for x in sc.get("scenes", []) if isinstance(x, dict) and (x.get("scene") or {}).get("type") in TYPES
              and x.get("ml") and x.get("cap")]
    if len(scenes) < 3:
        raise RuntimeError(f"AI script unusable ({len(scenes)} scenes)")
    sc["scenes"] = [x for x in (dict(x, scene=fix_scene(x["scene"])) for x in scenes[:6]) if x["scene"]]
    if len(sc["scenes"]) < 3:
        raise RuntimeError("AI scenes unusable after cleanup")
    return sc


def _txt(v) -> str:
    """On-screen text: plain string, no emoji (the Inter font can't draw them)."""
    return re.sub(r"[^\w\s.,!?'’:;%&()/+=·€₹$-]", "", str(v)).strip()[:26]


def fix_scene(sc: dict) -> dict | None:
    """Give every scene exactly the fields make_short.py draws (AI output varies)."""
    t = sc.get("type")
    out = {"type": t, "y": int(sc.get("y", 520)) if str(sc.get("y", "")).isdigit() else 520}
    for k in ("shake", "tick"):
        if sc.get(k):
            out[k] = True
    def line(v, size=90):
        if isinstance(v, dict):
            d = {"t": _txt(v.get("t", "")), "size": int(v.get("size", size)) if str(v.get("size", "")).isdigit() else size}
            if isinstance(v.get("c"), list) and len(v["c"]) == 3:
                d["c"] = v["c"]
            return d if d["t"] else None
        return {"t": _txt(v), "size": size} if _txt(v) else None
    if t in ("lines", "end"):
        ls = [line(v) for v in (sc.get("lines") or [])][:3]
        ls = [x for x in ls if x]
        if not ls:
            return None
        if t == "end":
            out["y"] = 330
        out["lines"] = ls
    elif t == "list":
        items = [_txt(v.get("t", "") if isinstance(v, dict) else v)[:18] for v in (sc.get("items") or [])][:4]
        items = [x for x in items if x]
        if not items:
            return None
        out.update(items=items, line1=_txt(sc.get("line1", "")) or "ITHU ARIYANAM", line1_y=330, y=560)
        if sc.get("footer"):
            out["footer"] = _txt(sc["footer"])
    elif t == "stop":
        out.update(line1=_txt(sc.get("line1", "")) or "STOP!", line1_y=960, line1_size=84)
    else:
        return None
    return out


def pick_clips(lines: list[str]) -> list[int]:
    """AI check of footage candidates: on-topic + safe for a friendly info channel."""
    r = ai_json("You choose background footage for a friendly Malayalam info Short about moving to Germany.",
                "Candidates:\n" + "\n".join(lines) + "\nKeep only clips that clearly fit everyday life, cities, travel, "
                "study, work, hospitals/nursing, food or Kerala/Germany scenery. REJECT war, attacks, accidents, protests, "
                "politics, religion, ads/brands, sports events, anything sad or violent. Return JSON {\"keep\": [numbers, best first]}")
    return [int(i) for i in r.get("keep", []) if str(i).isdigit()]


def build(sc: dict, vid: str) -> Path:
    from piper import PiperVoice, SynthesisConfig
    voice = PiperVoice.load(VOICE)
    cfg = SynthesisConfig(length_scale=0.9, noise_scale=0.6, noise_w_scale=0.7)
    work = OUT / vid
    work.mkdir(parents=True, exist_ok=True)
    t, scenes, caps, parts = LEAD, [], [], []
    for i, x in enumerate(sc["scenes"]):
        wp = work / f"s{i}.wav"
        with wave.open(str(wp), "wb") as w:
            voice.synthesize_wav(x["ml"], w, syn_config=cfg)
        with wave.open(str(wp)) as w:
            d = w.getnframes() / w.getframerate()
        start = t - (LEAD if i == 0 else 0)
        end = t + d + (GAP if i < len(sc["scenes"]) - 1 else TAIL)
        scenes.append(dict(x["scene"], start=round(start, 3), end=round(end, 3)))
        caps.append({"start": round(t, 3), "end": round(t + d, 3), "text": x["cap"]})
        parts.append((t, wp))
        t = end
    dur = round(t, 3)
    ins, filt = [], []
    for j, (st, wp) in enumerate(parts):
        ins += ["-i", str(wp)]
        filt.append(f"[{j}:a]adelay={int(st * 1000)}|{int(st * 1000)}[d{j}]")
    filt.append("".join(f"[d{j}]" for j in range(len(parts))) + f"amix=inputs={len(parts)}:normalize=0,apad,atrim=0:{dur}[v]")
    vo = work / "voice.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *ins, "-filter_complex", ";".join(filt), "-map", "[v]", str(vo)], check=True)
    spec = {"duration": dur, "logo": str(BRAND / "profile-picture.png"), "voice": str(vo), "scenes": scenes, "captions": caps,
            "presenter": str(BRAND / "meera-ai-host.png"), "stills": []}
    try:  # real-life footage behind the scenes (falls back to the animated background)
        import broll
        bgv, credits = broll.fetch(sc.get("broll") or [sc.get("topic", "Germany city")], dur, work / "broll", pick_clips)
        if bgv:
            spec["bg_video"] = bgv
            sc["credits"] = credits
            log(f"real footage: {len(credits)} clips")
    except Exception as e:  # noqa: BLE001
        log(f"real footage skipped: {str(e)[:120]}")
    (work / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
    out = work / "short.mp4"
    r = subprocess.run([sys.executable, str(VID / "make_short.py"), str(work / "spec.json"), str(out)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("render failed: " + (r.stderr or r.stdout)[-600:])
    log(f"made {vid} ({dur:.1f}s): {sc['title']}")
    return out


def upload(sc: dict, mp4: Path, vid: str) -> str:
    from googleapiclient.http import MediaFileUpload
    state = kp.load_state()
    yt = kp.youtube()
    kp.add_comments(yt, state)
    when = kp.next_slot(state)
    dup = kp.on_channel(yt, sc["title"])
    if dup:
        log(f"'{sc['title']}' is already on the channel ({dup}) - not uploading twice")
        return dup
    credit = ("\n\nFootage: " + "; ".join(sc["credits"])) if sc.get("credits") else ""
    body = {"snippet": {"title": sc["title"][:100], "description": sc.get("desc", "") + kp.FOOT + credit,
                        "tags": (sc.get("tags") or [])[:10] + kp.BASE_TAGS, "categoryId": "27",
                        "defaultLanguage": "ml", "defaultAudioLanguage": "ml"},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
                       "publishAt": when.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")}}
    res = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(mp4), mimetype="video/mp4", resumable=True)).execute()
    state["uploaded"][f"auto-{vid}"] = {"id": res["id"], "publish_at": when.isoformat(), "title": sc["title"]}
    kp.save_state(state)
    log(f"scheduled {vid} -> https://youtube.com/shorts/{res['id']} public {when:%a %d %b %H:%M} Berlin")
    return res["id"]


def make_one(upload_it: bool) -> None:
    s = load()
    vid = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    rec = {"id": vid, "status": "failed", "made_at": dt.datetime.now().timestamp()}
    try:
        sc = write(s)
        rec.update(topic=sc.get("topic", ""), title=sc["title"], script=sc)
        mp4 = build(sc, vid)
        rec["status"] = "made"
        if upload_it:
            rec["youtube_id"] = upload(sc, mp4, vid)
            rec["status"] = "scheduled"
            for p in (OUT / vid).glob("*"):  # posted videos are not kept
                if p.suffix in (".mp4", ".wav"):
                    p.unlink(missing_ok=True)
    except Exception as e:  # noqa: BLE001
        rec["error"] = str(e)[:300]
        log(f"FAILED: {rec['error']}")
    s["videos"].append(rec)
    save(s)
    if rec["status"] == "failed":
        raise SystemExit(1)


def run() -> None:
    state = kp.load_state()
    if [x for x in kp.SHORTS if x["file"] not in state["uploaded"] and (kp.VIDEOS / x["file"]).exists()]:
        kp.run()  # ready-made Shorts first
        return
    make_one(upload_it=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "run":
        run()
    elif cmd == "make":
        make_one(upload_it=False)
    else:
        for v in load()["videos"][-10:]:
            print(v["id"], v["status"], v.get("title", ""), v.get("youtube_id", ""), v.get("error", ""))
