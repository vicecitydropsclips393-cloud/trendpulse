"""TrendPulse: fully automatic trending YouTube Shorts.

find what's trending (Google Trends + YouTube trending) -> AI picks safe, high-potential topics ->
AI writes a hook-first script (viral-youtube-shorts / viral-hooks rules) -> free AI voice (edge-tts) ->
free images (Wikimedia Commons, or Pexels with PEXELS_API_KEY) + karaoke captions -> 1080x1920 Short ->
uploads to the TrendPulse YouTube channel with keyword title/description/tags -> Telegram report.

Commands (python tools/trends/trends.py <cmd>):
  auth        one-time: sign in and PICK THE TRENDPULSE CHANNEL (saves clipping/.tokens/youtube_trends.json)
  start/stop  switch the engine on/off (the scheduled task + Telegram /trends use this)
  cycle       one step of the engine: scan if stale, make videos if few ready, post if a slot is due
  scan        find + analyse trends now
  make [n]    make n videos now (default 1)
  post        post the next ready video now (ignores the time gap, keeps the daily cap)
  status      short report (also printed as JSON with --json)
Uses Claude when ANTHROPIC_API_KEY is in .env.local, otherwise Gemini (GEMINI_API_KEY).
Only ORIGINAL narration about public facts - never re-uploads anyone's video.
"""
from __future__ import annotations

import asyncio
import json
import os
import random
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "autoclip"))
from common import TOKENS, load_env  # noqa: E402
import maker  # noqa: E402  (gemini_json, build_ass)

DATA = ROOT / "clipping" / "trends"
VIDS = DATA / "videos"
CONFIG = DATA / "config.json"
STATE = DATA / "state.json"
LOGF = ROOT / "clipping" / "logs" / "trends.log"
LOCK = DATA / "cycle.lock"
UA = {"User-Agent": "JarvisTrendShorts/1.0 (personal tool)"}
NS = {"ht": "https://trends.google.com/trending/rss"}

DEFAULT_CONFIG = {
    "enabled": False,
    "channel_name": "TrendPulse",
    "posts_per_day": 4,            # each YouTube API upload costs 1,600 of the project's 10,000 daily units
    "post_hours": [9, 23],         # local time window for posting
    "min_gap_minutes": 150,        # spread posts over the day
    "regions": ["US", "GB", "IN"],
    "durations": [22, 35, 50],     # seconds; rotated so the channel has several lengths
    "voice": "en-US-AndrewMultilingualNeural",
    "voice_rate": "+8%",
    "privacy": "public",
    "keep_ready": 2,               # videos made ahead of time
    "scan_every_hours": 3,
    "min_score": 6,
    "niches": ["tech", "gaming", "entertainment", "movies & tv", "music", "sports", "money & business",
               "science", "internet culture", "cars", "food", "travel"],
    "token_file": "youtube_trends.json",
    # Cross-post every Short as an Instagram Reel through WoopSocial. Fill in the WoopSocial project + account
    # of the Instagram you want (free plan = 2 accounts per WoopSocial login), then set enabled true.
    "instagram": {"enabled": False, "key_env": "WOOPSOCIAL_API_KEY_TREND", "project_id": "", "account_id": ""},
    "tiktok": {"enabled": False, "key_env": "WOOPSOCIAL_API_KEY_TREND", "project_id": "", "account_id": ""},
    "category_id": "24",           # Entertainment
}

SAFE_RULES = """Never pick or write about: deaths, accidents, disasters, violence, crime accusations, court cases,
politics/elections, religion, health or medical claims, gambling, adult content, minors, or anything that could
defame a real person. No financial advice. Only state facts that are in the SOURCES given; if the sources are thin,
keep it to what is certain. No made-up quotes or numbers."""

# Rules from the installed skills (viral-youtube-shorts, viral-hooks, youtube/shorts)
SHORTS_RULES = """YouTube Shorts rules: the first sentence IS the hook (no intro, no 'hey guys', no 'in this video'):
a specific, concrete promise or surprising fact that is SPOKEN IN UNDER 3 SECONDS = at most 9 words, with the most
surprising word or number in the first 4 words (pattern interrupt: a number, a 'nobody noticed', a contradiction,
or an open question the viewer must stay to answer). The on-screen hook text and that first spoken line must work
together from frame 1. Escalate with a twist or stakes-raise around
5-8 seconds. Land the payoff before the end. The LAST sentence must loop naturally back into the first line.
Short punchy spoken sentences, 8-14 words, no lists, no emojis, no hashtags in the narration.
Never say 'subscribe'; a soft 'follow for tomorrow's trend' style line is allowed only if it still loops.
On-screen hook text: 3-6 words, all the curiosity, no answer. Title: under 70 characters, main search keyword
in the first 4 words, curiosity gap, no clickbait lies, ends with ' #Shorts'.
VIRALITY (going-viral skill): this channel's goal is FOLLOW + SHARE. Fire a HIGH-AROUSAL emotion (awe, indignation,
'almost nobody knows', FOMO) - never calm, neutral news reading. Make the viewer look smart/early if they share it.
Open a curiosity gap in the hook and PROMISE a payoff ('and the last detail is the wildest'), then WITHHOLD it:
escalate beat by beat, re-hook at about 4 s and 9 s ('but here's what nobody noticed...', 'and it gets stranger...'),
and save the single most surprising fact for the final beat - never resolve the loop early. Every loop you open must
close (tease, never lie). Rotate the hook angle (contrarian / result-first / 'nobody noticed' / numbered / question)."""


# Roblox lane (owner's request 2026-11-29): funny Roblox Shorts mixed in between the other trends.
ROBLOX_PICK = """ROBLOX LANE: also include 3-4 topics with niche exactly "roblox" (Roblox news, viral Roblox games or updates,
funny things players are into right now - from the news-roblox and youtube-gaming items). Their angle must be FUNNY
(absurd game ideas, relatable gamer humour, ironic twists), still only using facts from the sources. NEVER pick for
this lane: child safety, abuse, lawsuits, crime, scams, malware, cheats/exploits, 'free robux' or codes lists, or
stock/finance news - those are not comedy topics. Never mock real children or named players."""
ROBLOX_TONE = """ TONE FOR THIS ONE: a COMEDY Short about Roblox (comedy lane - its goal is SHARES + COMMENTS: people send
funny Shorts to friends). Comedy craft, use at least three of these:
- RELATABLE SETUP: open on a situation every player knows ('You join a Roblox game for 5 minutes. It is now 3 AM.')
  or the single most absurd fact from the sources, said dead-serious. Hook still <= 9 words, funniest word early.
- MISDIRECTION: set up an expectation, then flip it on the last word of the sentence (the punchline word goes LAST).
- RULE OF THREE: two normal items, the third absurd ('a sword, a shield, and emotional damage').
- DEADPAN UNDERSTATEMENT / over-specific exaggeration ('exactly 4,000 hours, give or take a childhood').
- ESCALATION: each beat more ridiculous than the last; a joke or twist every 2 sentences, no flat info sentences.
- CALLBACK ENDING: the last line calls back the first joke so the loop restarts on a laugh.
Narrator persona: a calm, slightly tired documentary voice treating silly gaming news like serious world events.
End with a light comment bait the audience can answer in one word or a game name (it goes in first_comment too).
Keep it 18-24 seconds. Keep every factual claim from the sources; jokes are about the situation and gamers in general,
never about real kids or named players, never mean. Title: funny and searchable ('Roblox' in the first 3 words).
Image search terms: generic gaming images (e.g. 'video game controller', 'gaming setup', 'blocky toy figures',
'surprised gamer', 'esports arena'); do not request Roblox logos or screenshots."""

# Personality for every video (comedy upgrade, owner 2026-12-05): faceless channels that grow have a voice.
PERSONALITY = """ CHANNEL VOICE: confident, quick, a little witty - like a friend who always knows what's going on.
Add exactly one light witty aside or wry observation per video (never a joke about victims, tragedies, health or
real people's looks). Speak TO the viewer ('you'), not about 'people'. The second-to-last line may be a 5-word
follow nudge that still flows into the loop, e.g. 'One trend a day, right here.'"""


# ---------------------------------------------------------------- basics

def log(msg: str) -> None:
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line, flush=True)
    LOGF.parent.mkdir(parents=True, exist_ok=True)
    with LOGF.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def read_json(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def write_json(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    for i in range(10):  # OneDrive sync or the Jarvis Trends tab can hold the file for a moment
        try:
            tmp.replace(p)
            return
        except PermissionError:
            time.sleep(0.5 + i * 0.5)
    p.write_text(tmp.read_text(encoding="utf-8"), encoding="utf-8")


def cfg() -> dict:
    c = read_json(CONFIG, {})
    if not CONFIG.exists():
        write_json(CONFIG, DEFAULT_CONFIG)
    return {**DEFAULT_CONFIG, **c}


def set_cfg(**kw) -> None:
    write_json(CONFIG, {**cfg(), **kw})


def state() -> dict:
    s = read_json(STATE, {})
    s.setdefault("topics", [])
    s.setdefault("used", {})
    s.setdefault("videos", [])
    return s


def telegram(text: str) -> None:
    """Report to the admins of the Telegram bot (@ViceCityDropsBot)."""
    # the dedicated TrendPulse bot if it exists, otherwise @ViceCityDropsBot
    token = os.environ.get("TRENDPULSE_BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")
    admins = read_json(ROOT / "tools" / "telegram-bot" / "config.json", {}).get("admins", [])
    if os.environ.get("TRENDPULSE_ADMINS"):  # the cloud copy has no telegram-bot folder
        admins = [int(x) for x in os.environ["TRENDPULSE_ADMINS"].split(",") if x.strip()]
    for a in admins if token else []:
        try:
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=20,
                          json={"chat_id": a, "text": text[:4000], "disable_web_page_preview": True})
        except requests.RequestException:
            pass


def as_obj(res) -> dict:
    """The AI sometimes answers a bare JSON list (e.g. the topics array) instead of the object asked for.
    That crashed the cloud scan 5 times (2-4 Dec): normalise every answer to a dict."""
    if isinstance(res, dict):
        return res
    if isinstance(res, list):
        if len(res) == 1 and isinstance(res[0], dict) and not {"key", "topic"} & set(res[0]):
            return res[0]
        return {"topics": [x for x in res if isinstance(x, dict)], "items": res}
    return {}


def ai_json(system: str, prompt: str) -> dict:
    """Claude if ANTHROPIC_API_KEY is set, else Gemini. Always returns a dict."""
    return as_obj(_ai_json(system, prompt))


def _ai_json(system: str, prompt: str):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if key:
        try:
            r = requests.post("https://api.anthropic.com/v1/messages", timeout=180, headers={
                "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={"model": os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5"), "max_tokens": 6000,
                      "system": system + "\nReply with one JSON object only, no markdown.",
                      "messages": [{"role": "user", "content": prompt}]})
            r.raise_for_status()
            text = "".join(b.get("text", "") for b in r.json()["content"]).strip()
            return json.loads(re.sub(r"^```(?:json)?|```$", "", text).strip())
        except Exception as e:  # noqa: BLE001
            log(f"Claude failed ({str(e)[:120]}) - using Gemini")
    try:
        return maker.gemini_json(system, prompt)
    except Exception as e:  # noqa: BLE001 - last resort: free local Ollama on this laptop
        res = ollama_json(system, prompt)
        if res is None:
            raise
        log(f"Gemini failed ({str(e)[:80]}) - used local Ollama")
        return res


def ollama_json(system: str, prompt: str) -> dict | None:
    base = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
    try:
        r = requests.post(f"{base}/api/chat", timeout=600, json={
            "model": os.environ.get("OLLAMA_MODEL", "qwen3:4b"), "stream": False, "format": "json", "think": False,
            "messages": [{"role": "system", "content": system + "\nReply with one JSON object only."},
                         {"role": "user", "content": prompt}]})
        r.raise_for_status()
        return json.loads(r.json()["message"]["content"])
    except Exception:  # noqa: BLE001 - not installed / not running / bad JSON
        return None


# ---------------------------------------------------------------- YouTube API

def yt(c: dict | None = None):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    c = c or cfg()
    f = TOKENS / c["token_file"]
    if not f.exists():  # trending lookups work with the clipper's token too; uploads need the TrendPulse one
        f = TOKENS / "youtube.json"
    creds = Credentials.from_authorized_user_file(str(f))
    if not creds.valid:
        creds.refresh(Request())
        f.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def auth() -> None:
    from google_auth_oauthlib.flow import InstalledAppFlow
    from publishers import YT_SCOPES, YT_SECRET

    print("A browser opens. Sign in with the TrendPulse Google account and when Google asks which channel,")
    print(f"PICK THE {cfg()['channel_name'].upper()} CHANNEL (not ViceCityDrops).")
    # TrendPulse's own Google Cloud project (own daily upload quota) if its key file exists, else the shared one
    own = TOKENS / cfg().get("client_file", "youtube_trends_client.json")
    flow = InstalledAppFlow.from_client_secrets_file(str(own if own.exists() else YT_SECRET), YT_SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent select_account")
    f = TOKENS / cfg()["token_file"]
    f.write_text(creds.to_json(), encoding="utf-8")
    me = yt().channels().list(part="snippet", mine=True).execute().get("items", [])
    name = me[0]["snippet"]["title"] if me else "?"
    log(f"YouTube connected for trends: channel '{name}'")
    if name.lower() != cfg()["channel_name"].lower():
        print(f"WARNING: this token is for '{name}', not {cfg()['channel_name']}. Run auth again and pick the right channel.")


# ---------------------------------------------------------------- 1. find + analyse trends

def google_trends(geo: str) -> list[dict]:
    r = requests.get(f"https://trends.google.com/trending/rss?geo={geo}", headers=UA, timeout=30)
    r.raise_for_status()
    out = []
    for it in ET.fromstring(r.content).iter("item"):
        news = [{"title": n.findtext("ht:news_item_title", "", NS), "source": n.findtext("ht:news_item_source", "", NS),
                 "url": n.findtext("ht:news_item_url", "", NS)} for n in it.findall("ht:news_item", NS)]
        out.append({"from": f"google-{geo}", "title": it.findtext("title", ""),
                    "traffic": it.findtext("ht:approx_traffic", "", NS), "news": news[:3]})
    return out


def youtube_trending(geo: str) -> list[dict]:
    res = yt().videos().list(part="snippet,statistics", chart="mostPopular", regionCode=geo, maxResults=25).execute()
    return [{"from": f"youtube-{geo}", "title": v["snippet"]["title"], "channel": v["snippet"]["channelTitle"],
             "views": v.get("statistics", {}).get("viewCount"), "tags": v["snippet"].get("tags", [])[:6],
             "desc": v["snippet"].get("description", "")[:200]} for v in res.get("items", [])]


def tiktok_trending(geo: str = "US") -> list[dict]:
    """TikTok Creative Center 'popular hashtags' (public page, rendered by JS -> read with headless Edge).
    TikTok sometimes blocks automated visits: then this returns [] and the scan goes on without it."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge" if sys.platform == "win32" else None, headless=True)
        try:
            pg = b.new_page(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                                       "Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
                            locale="en-US", viewport={"width": 1366, "height": 900})
            pg.goto(f"https://ads.tiktok.com/business/creativecenter/inspiration/popular/hashtag/pc/en?region={geo}",
                    timeout=60000, wait_until="domcontentloaded")
            pg.wait_for_timeout(8000)
            for _ in range(3):  # list shows 3 rows, then 'View more' loads the rest
                try:
                    pg.get_by_text("View more", exact=True).first.click(timeout=4000)
                    pg.wait_for_timeout(2500)
                except Exception:  # noqa: BLE001
                    break
            text = pg.inner_text("body")
        finally:
            b.close()
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    out = []
    for i, x in enumerate(lines):
        if re.fullmatch(r"#\s?[\wÀ-￿.]+", x):
            nxt = " ".join(lines[i + 1:i + 3])
            out.append({"from": f"tiktok-{geo}", "title": x.replace(" ", ""), "posts": nxt[:60]})
    return out[:25]


def roblox_trending() -> list[dict]:
    """Free Roblox trend signals: today's top posts in the Roblox community (Reddit, public JSON) and Roblox videos
    in YouTube's gaming chart (1 quota unit). Used for the funny Roblox Shorts lane."""
    out = []
    try:  # Google News, last 2 days (Reddit blocks scripted reads)
        r = requests.get("https://news.google.com/rss/search?q=roblox+when:2d&hl=en-US&gl=US&ceid=US:en", headers=UA, timeout=20)
        for it in list(ET.fromstring(r.content).iter("item"))[:20]:
            out.append({"from": "news-roblox", "title": it.findtext("title", "")[:160], "url": it.findtext("link", "")})
    except Exception as e:  # noqa: BLE001
        log(f"roblox source google news failed: {str(e)[:100]}")
    try:
        res = yt().videos().list(part="snippet,statistics", chart="mostPopular", regionCode="US",
                                 videoCategoryId="20", maxResults=50).execute()
        out += [{"from": "youtube-gaming-US", "title": v["snippet"]["title"], "channel": v["snippet"]["channelTitle"],
                 "views": v.get("statistics", {}).get("viewCount")}
                for v in res.get("items", []) if "roblox" in (v["snippet"]["title"] + " ".join(v["snippet"].get("tags", []))).lower()]
    except Exception as e:  # noqa: BLE001
        log(f"roblox source youtube gaming chart failed: {str(e)[:100]}")
    return out


def scan() -> list[dict]:
    c = cfg()
    raw = []
    if c.get("roblox_every"):
        rb = roblox_trending()
        raw += rb
        log(f"roblox trends: {len(rb)} items")
    for geo in c["regions"]:
        for fn in (google_trends, youtube_trending):
            try:
                raw += fn(geo)
            except Exception as e:  # noqa: BLE001
                log(f"trend source {fn.__name__}({geo}) failed: {str(e)[:120]}")
    s0 = state()
    try:
        tt = tiktok_trending(c.get("tiktok_region", "US"))
        if tt:
            s0["tiktok_tags"], s0["tiktok_tags_at"] = [t["title"] for t in tt], time.time()
            write_json(STATE, s0)
        raw += tt
    except Exception as e:  # noqa: BLE001
        log(f"trend source tiktok_trending failed (skipped): {str(e)[:120]}")
    if not raw:
        raise RuntimeError("no trend sources worked")
    # trending hashtag pool from REAL data: tags + #hashtags on today's YouTube trending videos (counted, most used first)
    from collections import Counter
    pool = Counter()
    for it in raw:
        if str(it.get("from", "")).startswith("youtube"):
            for tg in (it.get("tags") or []) + re.findall(r"#(\w{3,30})", f"{it.get('title', '')} {it.get('desc', '')}"):
                tg = re.sub(r"[^\w]", "", str(tg))
                if 3 <= len(tg) <= 30 and tg.lower() not in {"shorts", "short", "viral", "fyp", "trending"}:
                    pool["#" + tg] += 1
    s1 = state()
    s1["trend_tags"], s1["trend_tags_at"] = [t for t, _ in pool.most_common(60)], time.time()
    write_json(STATE, s1)
    s = state()
    recent = [k for k, d in s["used"].items() if d >= (date.today() - timedelta(days=4)).isoformat()]
    # learn from our own results (YouTube stats + niche): what our audience actually watched
    done = [v for v in s["videos"] if v.get("stats")]
    done.sort(key=lambda v: -v["stats"].get("views", 0))
    learned = [{"topic": v["topic"], "niche": v.get("niche"), "views": v["stats"].get("views", 0),
                "likes": v["stats"].get("likes", 0)} for v in done[:8]]
    res = ai_json(
        "You are the trend analyst for a faceless YouTube Shorts channel that covers EVERY trending niche "
        f"({', '.join(c['niches'])}). You pick topics a broad 13-40 audience will stop scrolling for.",
        f"""TRENDS RIGHT NOW (Google Trends daily searches with news headlines, YouTube trending videos, and TikTok's
most popular hashtags this week - a topic trending on several of them is a stronger pick):
{json.dumps(raw, ensure_ascii=False)[:30000]}

Already covered recently (skip): {recent}

OUR OWN RESULTS so far (best first; lean toward niches/angles that got views, avoid ones that flopped):
{json.dumps(learned, ensure_ascii=False) if learned else "no data yet"}
SELF-TUNING (from YouTube + Instagram + TikTok views): favour niches {s.get('tune', {}).get('favour', [])},
avoid niches {s.get('tune', {}).get('avoid', [])} unless the trend is huge.

{SAFE_RULES}

{ROBLOX_PICK if c.get("roblox_every") else ""}
Pick the 12 best topics to make an ORIGINAL explainer Short about (we narrate facts; we never reuse anyone's video).
Prefer: rising interest, broad appeal, a clear 'why is everyone talking about this' answer, evergreen curiosity.
Return JSON: {{"topics": [{{"key": "short-slug", "topic": "...", "niche": "one of the niches", "why_trending": "...",
"angle": "the specific curiosity angle for a Short", "facts": ["only facts visible in the sources above"],
"sources": ["news urls from above"], "score": 1-10, "safe": true}}]}}""")
    topics = [t for t in res.get("topics", []) if isinstance(t, dict) and t.get("safe") and t.get("key")]
    for t in topics:  # 'Gaming' and 'gaming' were counted as two niches in the self-tuning
        t["niche"] = str(t.get("niche") or "").strip().lower()
    topics.sort(key=lambda t: -float(t.get("score", 0)))
    s["topics"], s["scanned_at"] = topics, time.time()
    write_json(STATE, s)
    log(f"scan: {len(raw)} trend items -> {len(topics)} topics: " + "; ".join(t["topic"] for t in topics[:6]))
    telegram(f"🔎 {c['channel_name']} live: scanned {len(raw)} trends ({', '.join(c['regions'])}). Top picks:\n"
             + "\n".join(f"{t.get('score')}/10 [{t.get('niche')}] {t['topic']}" for t in topics[:5]))
    return topics


# ---------------------------------------------------------------- 2. script

def comedy_check(t: dict, sc: dict) -> dict:
    """Comedy lane: a full rewrite pass deletes every joke (seen 2026-12-05), so only cut sentences that state a
    false or unsupported FACT and keep the rest of the script word for word."""
    parts = [p for p in re.split(r"(?<=[.!?])\s+", str(sc.get("narration", "")).strip()) if p]
    res = ai_json(
        "You check comedy Shorts for false facts. Jokes, hyperbole and relatable 'you' situations are NOT facts.",
        f"""SOURCES: {json.dumps(t.get('facts', []) + [t.get('why_trending', '')], ensure_ascii=False)}
SENTENCES: {json.dumps(dict(enumerate(parts)), ensure_ascii=False)}
List only the sentence numbers that state a concrete fact (numbers, what a company/person did, records, dates) that
the sources do NOT support, or that mock a real person or child. Obvious jokes and exaggeration are fine.
{SAFE_RULES}
Return JSON: {{"bad": [sentence numbers], "why": ["short reason per number"]}}""")
    bad = {int(i) for i in res.get("bad", []) if str(i).isdigit()}
    keep = [p for i, p in enumerate(parts) if i not in bad]
    if bad:
        log(f"comedy check removed {len(bad)} sentence(s): {res.get('why')}")
    if len(" ".join(keep).split()) < 0.5 * len(" ".join(parts).split()):
        raise RuntimeError("comedy script had too many unsupported facts")
    sc["narration"] = " ".join(keep)
    return sc


def fact_check(t: dict, sc: dict) -> dict:
    """Second AI pass: drop or soften every claim the sources don't directly support (no defamation, no inventions)."""
    if str(t.get("niche", "")).lower() == "roblox":
        return comedy_check(t, sc)
    res = ai_json(
        "You are a strict fact-checker for a news-style YouTube Short. You only trust the SOURCES given.",
        f"""SOURCES (trend data, headlines, video titles): {json.dumps(t.get('facts', []) + [t.get('why_trending', '')], ensure_ascii=False)}
{json.dumps(t.get('sources', [])[:3])}

NARRATION: {sc['narration']}

Rewrite the narration so that EVERY concrete claim (names doing things, numbers, quotes, links between people)
is directly supported by the sources. Remove or soften anything that is not ('reportedly', 'fans are saying'
only if the sources say fans are talking). Keep the hook first sentence strong, keep it about the same length,
keep a looping last line. {SAFE_RULES}
{"COMEDY SHORT: obvious jokes, hyperbole, relatable gamer situations addressed to 'you' and absurd comparisons are NOT"
 " factual claims - KEEP them word for word (the humour is the point). Only fix statements that present a fact about"
 " the game, a company, numbers or real people. If a joke could be mistaken for a fact, rephrase it so it is clearly"
 " a joke (e.g. 'probably', 'basically', 'in gamer terms') instead of deleting it." if str(t.get("niche", "")).lower() == "roblox"
 else "Keep the one witty aside if it states no fact."}
Return JSON: {{"narration": "...", "removed": ["claims you removed"]}}""")
    new = (res.get("narration") or "").strip()
    if len(new.split()) >= 0.5 * len(sc["narration"].split()):  # never accept an empty/gutted rewrite
        res["narration"] = new
    else:
        log("fact-check returned too little text - topic skipped as too thin")
        raise RuntimeError("not enough verified facts for this topic")
    if res.get("narration"):
        if res.get("removed"):
            log(f"fact-check removed: {res['removed']}")
        sc["narration"] = res["narration"]
    return sc


def write_script(t: dict, seconds: int) -> dict:
    words = int(seconds * 2.4)  # edge-tts speaks ~2.5 words/s: keep videos at the length asked
    sc = ai_json(
        "You write viral, factual YouTube Shorts scripts for a faceless trend channel. " + SHORTS_RULES
        + (ROBLOX_TONE if str(t.get("niche", "")).lower() == "roblox" else PERSONALITY) + growth_rules(),
        f"""TOPIC: {t['topic']}  (niche: {t.get('niche')})
WHY TRENDING: {t.get('why_trending')}
ANGLE: {t.get('angle')}
SOURCES / FACTS: {json.dumps(t.get('facts', []), ensure_ascii=False)}  {json.dumps(t.get('sources', [])[:3])}

{SAFE_RULES}

Length: about {words} spoken words (~{seconds} seconds).
Return JSON:
{{"title": "...", "hook_text": "3-6 words on screen", "narration": "the full voiceover",
"image_queries": ["4-6 short Wikimedia Commons search terms for real photos of the people/products/places named"],
"description": "2-3 lines: first line has the main keyword, then 1-2 lines of context. No links.",
"keywords": ["main search keyword", "4-6 more long-tail search phrases people type"],
"tags": ["12-18 YouTube tags, search phrases"], "hashtags": ["#Shorts", "2 topic hashtags"],
"ig_keywords": ["3-4 phrases people type into Instagram search for this topic, main one first"],
"ig_hashtags": ["exactly 5 Instagram hashtags sized for a small account: 2-3 niche (<50k posts, specific to this topic),
1-2 mid (50k-500k), at most 1 broad; all must describe THIS video; no #follow4follow/#like4like style tags"],
"tiktok_hashtags": ["4-5 TikTok hashtags: the topic's own tag first, plus any of TODAY'S TRENDING TAGS below
that truly match this video (never an unrelated trending tag)"],
"first_comment": "a short question that invites comments (answerable in one word)"}}

TODAY'S TRENDING TAGS (TikTok Creative Center + tags on today's YouTube trending videos; use in ig_hashtags,
tiktok_hashtags and hashtags ONLY if the tag's subject is literally in this video - e.g. never #spotifywrapped on a
game video; a matching trending tag is worth a lot, an unrelated one gets the post suppressed):
{(state().get('tiktok_tags', [])[:25] + state().get('trend_tags', [])[:40])}""")
    sc = fact_check(t, sc)
    # the narration is SPOKEN: drop stage directions / on-screen notes the AI sometimes writes ([Visual: ...], (cut to ...))
    sc["narration"] = re.sub(r"\s{2,}", " ", re.sub(r"\[[^\]]*\]|\((?:visual|cut|b-roll|on-screen|text)[^)]*\)", " ",
                                                   str(sc.get("narration", "")), flags=re.I)).strip()
    # hard length cap: the AI often writes 2-3x too much (a 78 s video when 25 s was asked; >30 s videos flop)
    limit = words
    parts = re.split(r"(?<=[.!?])\s+", str(sc.get("narration", "")).strip())
    out = []
    for p_ in parts:
        if out and len(" ".join(out + [p_]).split()) > limit:
            break
        out.append(p_)
    if out and len(" ".join(out).split()) < len(" ".join(parts).split()):
        sc["narration"] = " ".join(out)
    return sc


# ---------------------------------------------------------------- 3. voice

async def _tts(text: str, voice: str, rate: str, mp3: Path) -> list[dict]:
    import edge_tts
    com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    words = []
    with mp3.open("wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                st = ch["offset"] / 1e7
                words.append({"word": ch["text"], "start": st, "end": st + ch["duration"] / 1e7})
    return words


def voice(text: str, mp3: Path) -> list[dict]:
    """edge-tts sometimes returns 'No audio was received' for a moment: retry, then try a second voice."""
    c = cfg()
    text = re.sub(r"[^\w\s.,!?'’\-:;%$&()]", "", text).strip()  # emojis/odd symbols can make the service return nothing
    last = None
    for v in (c["voice"], c["voice"], "en-US-GuyNeural"):
        try:
            words = asyncio.run(_tts(text, v, c["voice_rate"], mp3))
            if mp3.exists() and mp3.stat().st_size > 1000:
                return words
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(3)
    raise RuntimeError(f"voice failed: {last}")


# ---------------------------------------------------------------- 4. visuals

def wikimedia(q: str) -> dict | None:
    r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 6,
        "gsrsearch": f"{q} filetype:bitmap", "prop": "imageinfo", "iiprop": "url|extmetadata|size", "iiurlwidth": 1280})
    pages = sorted((r.json().get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    for p in pages:
        i = (p.get("imageinfo") or [{}])[0]
        if i.get("width", 0) >= 600 and i.get("thumburl"):
            m = i.get("extmetadata", {})
            artist = re.sub(r"<[^>]+>", "", m.get("Artist", {}).get("value", "")).strip()[:60]
            return {"url": i["thumburl"], "credit": f"{artist or 'Wikimedia Commons'} ({m.get('LicenseShortName', {}).get('value', 'CC')})",
                    "page": i.get("descriptionurl", "")}
    return None


def pexels(q: str) -> dict | None:
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return None
    r = requests.get("https://api.pexels.com/v1/search", headers={"Authorization": key}, timeout=30,
                     params={"query": q, "per_page": 3, "orientation": "portrait"})
    ph = (r.json().get("photos") or [None])[0] if r.ok else None
    return {"url": ph["src"]["large2x"], "credit": f"{ph['photographer']} (Pexels)", "page": ph["url"]} if ph else None


def title_card(text: str, out: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1080, 1920))
    d = ImageDraw.Draw(img)
    top, bot = random.choice([((20, 24, 60), (120, 20, 90)), ((10, 30, 60), (0, 140, 160)), ((40, 10, 10), (200, 80, 0))])
    for y in range(1920):
        k = y / 1919
        d.line([(0, y), (1080, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * k) for i in range(3)))
    font = None
    for f in ("arialbd.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):  # Windows, then the cloud (Ubuntu)
        try:
            font = ImageFont.truetype(f, 96)
            break
        except OSError:
            continue
    font = font or ImageFont.load_default()
    lines, line = [], ""
    for w in text.upper().split():
        if len(line + " " + w) > 14:
            lines.append(line)
            line = w
        else:
            line = (line + " " + w).strip()
    lines.append(line)
    y = 960 - len(lines) * 60
    for ln in lines:
        wdt = d.textlength(ln, font=font)
        d.text(((1080 - wdt) / 2, y), ln, font=font, fill="white", stroke_width=4, stroke_fill="black")
        y += 120
    img.save(out, quality=92)


def get_images(queries: list[str], folder: Path, topic: str) -> tuple[list[Path], list[str]]:
    imgs, credits, seen = [], [], set()
    for q in queries[:6]:
        for src in (pexels, wikimedia):
            try:
                hit = src(q)
            except Exception:  # noqa: BLE001
                hit = None
            if hit and hit["url"] not in seen:
                try:
                    r = requests.get(hit["url"], headers=UA, timeout=60)
                    r.raise_for_status()
                except requests.RequestException:
                    continue
                p = folder / f"img{len(imgs)}.jpg"
                p.write_bytes(r.content)
                imgs.append(p)
                credits.append(f"{hit['credit']} {hit['page']}".strip())
                seen.add(hit["url"])
                break
    while len(imgs) < 3:  # never fewer than 3 pictures: fill with branded title cards
        p = folder / f"card{len(imgs)}.jpg"
        title_card(topic if not imgs else random.choice(queries or [topic]), p)
        imgs.append(p)
    return imgs, credits


# ---------------------------------------------------------------- 5. render

def ff(args: list[str], cwd: Path) -> None:
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", *args], cwd=str(cwd), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"ffmpeg: {r.stderr[-400:]}")


def audio_len(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def render(folder: Path, imgs: list[Path], mp3: Path, words: list[dict], hook: str) -> Path:
    total = audio_len(mp3) + 0.4
    # 3-SECOND HOOK: two fast cuts (1.5 s each) with a strong punch-zoom open the video, so the first
    # 3 seconds already move; the remaining images share the rest of the time.
    hook_len = 1.5 if len(imgs) >= 3 and total > 12 else 0
    order = ([imgs[0], imgs[1]] + imgs) if hook_len else imgs
    lens = ([hook_len, hook_len] + [(total - 2 * hook_len) / len(imgs)] * len(imgs)) if hook_len else [total / len(imgs)] * len(imgs)
    parts = []
    for i, img in enumerate(order):
        seg = lens[i]
        frames = int(seg * 30) + 1
        out = folder / f"part{i}.mp4"
        zin = i % 2 == 0  # alternate zoom in / zoom out
        z = f"1+0.12*on/{frames}" if zin else f"1.12-0.12*on/{frames}"
        if hook_len and i < 2:
            z = f"1.25-0.25*on/{frames}"  # punch-in: starts close, pulls out fast
        vf = ("[0]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=28:2,eq=brightness=-0.08[bg];"
              "[0]scale=1080:1920:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,"
              f"scale=1296:2304,zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=30,"
              "format=yuv420p")
        ff(["-loop", "1", "-framerate", "30", "-t", f"{seg:.3f}", "-i", img.name, "-filter_complex", vf,
            "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", out.name], folder)
        parts.append(out.name)
    (folder / "parts.txt").write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
    ff(["-f", "concat", "-safe", "0", "-i", "parts.txt", "-c", "copy", "slides.mp4"], folder)
    ass = folder / "captions.ass"
    ass.write_text(maker.build_ass([{"words": words}], 0.0, total, hook), encoding="utf-8")
    final = folder / "short.mp4"
    ff(["-i", "slides.mp4", "-i", mp3.name, "-vf", "ass=captions.ass", "-c:v", "libx264", "-preset", "medium",
        "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", final.name], folder)
    for p in parts + ["slides.mp4"]:
        (folder / p).unlink(missing_ok=True)
    return final


# ---------------------------------------------------------------- make

def make(n: int = 1) -> int:
    c, made = cfg(), 0
    for _ in range(n):
        s = state()
        if not s["topics"] or time.time() - s.get("scanned_at", 0) > c["scan_every_hours"] * 3600:
            scan()
            s = state()
        todo = [t for t in s["topics"] if t["key"] not in s["used"] and float(t.get("score", 0)) >= c["min_score"]]
        if not todo:
            log("make: no fresh topics left (will rescan next time)")
            s["scanned_at"] = 0
            write_json(STATE, s)
            break
        t = todo[0]
        # Roblox lane: every Nth video is a funny Roblox Short (if a Roblox topic is available), mixed in between
        every = int(c.get("roblox_every") or 0)
        if every:
            rb = [x for x in todo if x.get("niche") == "roblox"]
            others = [x for x in todo if x.get("niche") != "roblox"]
            since = 0
            for v in reversed(s["videos"]):
                if v.get("niche") == "roblox":
                    break
                since += 1
            if rb and since >= every - 1:
                t = rb[0]
            elif others:
                t = others[0]
        seconds = c["durations"][len(s["videos"]) % len(c["durations"])]
        vid = f"{datetime.now():%Y%m%d-%H%M%S}-{t['key'][:30]}"
        folder = VIDS / vid
        folder.mkdir(parents=True, exist_ok=True)
        s["used"][t["key"]] = date.today().isoformat()
        write_json(STATE, s)
        try:
            sc = write_script(t, seconds)
            mp3 = folder / "voice.mp3"
            words = voice(sc["narration"], mp3)
            imgs, credits = get_images(sc.get("image_queries", []), folder, t["topic"])
            path = render(folder, imgs, mp3, words, sc.get("hook_text", ""))
            rec = {"id": vid, "topic": t["topic"], "niche": t.get("niche"), "seconds": round(audio_len(mp3)),
                   "file": str(path.relative_to(ROOT)), "status": "ready", "made_at": time.time(),
                   "script": sc, "credits": credits, "sources": t.get("sources", [])[:3]}
            made += 1
            log(f"made {vid} ({rec['seconds']}s): {sc.get('title')}")
            telegram(f"🎬 {c['channel_name']} live: made a {rec['seconds']}s video\n{sc.get('title')}\n"
                     f"Hook: {sc.get('hook_text', '')} · niche: {t.get('niche')}\nIt posts at the next free slot.")
        except Exception as e:  # noqa: BLE001
            rec = {"id": vid, "topic": t["topic"], "status": "failed", "error": str(e)[:300], "made_at": time.time()}
            log(f"make FAILED for '{t['topic']}': {e}")
            telegram(f"⚠️ {c['channel_name']}: making a video about '{t['topic']}' failed: {str(e)[:200]}")
        s = state()
        s["videos"].append(rec)
        write_json(STATE, s)
    return made


# ---------------------------------------------------------------- post

def description(v: dict) -> str:
    sc = v["script"]
    lines = [sc.get("description", "").strip(), "",
             "Keywords: " + ", ".join(sc.get("keywords", [])[:6]), ""]
    if v.get("sources"):
        lines += ["Sources:"] + [f"• {u}" for u in v["sources"]] + [""]
    if v.get("credits"):
        lines += ["Images:"] + [f"• {c}" for c in v["credits"]] + [""]
    lines += [f"{cfg()['channel_name']}: the internet's biggest trends, explained in under a minute.",
              cross_promo("youtube"),
              " ".join(dict.fromkeys(["#Shorts"] + [h for h in sc.get("hashtags", []) if h.startswith("#")][:3]))]
    return "\n".join(lines)[:4900]


def cross_promo(platform: str) -> str:
    """Send followers between our own accounts (IG/TikTok had 0 followers while YouTube grows). Handles come from
    config 'handles' {youtube, instagram, tiktok}; empty = no line."""
    h = {"youtube": "@trendpulse070", "instagram": "@trendpulse.now", "tiktok": "@trendpulse3767",
         **(cfg().get("handles") or {})}
    others = {"youtube": f"Also on Instagram {h['instagram']} and TikTok {h['tiktok']}",
              "instagram": f"Daily trend Shorts on YouTube {h['youtube']} · TikTok {h['tiktok']}",
              "tiktok": f"More on YouTube {h['youtube']} + IG {h['instagram']}"}
    return others.get(platform, "")


def clean_tags(tags) -> list[str]:
    """'#Tag' strings only, no spaces, no #shorts, no engagement-farm tags."""
    bad = {"#shorts", "#follow4follow", "#like4like", "#f4f", "#l4l", "#followforfollow", "#likeforlike"}
    out = []
    for h in tags or []:
        if not isinstance(h, str):
            continue
        h = "#" + re.sub(r"[^\w]", "", h.lstrip("#"))
        if len(h) > 2 and h.lower() not in bad:
            out.append(h)
    return list(dict.fromkeys(out))


def instagram_caption(v: dict) -> str:
    """Keyword-first Reel caption: hook title, context, a search-keyword line, 3-5 sized hashtags."""
    sc = v["script"]
    title = re.sub(r"\s*#shorts\b", "", sc.get("title", v["topic"]), flags=re.I).strip()
    tags = clean_tags(sc.get("ig_hashtags")) or clean_tags(sc.get("hashtags"))[:2]
    tags = list(dict.fromkeys(tags + ["#TrendingNow", "#Explained"]))[:5]
    kw = sc.get("ig_keywords") or sc.get("keywords", [])
    parts = [title, sc.get("description", "").split("\n")[0], sc.get("first_comment", ""), " · ".join(kw[:4]),
             "Follow for the internet's biggest trends, explained daily 📈", cross_promo("instagram"), " ".join(tags)]
    if v.get("credits"):
        parts.insert(-1, "Images: " + "; ".join(c.split(" http")[0] for c in v["credits"]))
    return "\n\n".join(p for p in parts if p)[:2200]


def tiktok_caption(v: dict) -> str:
    """TikTok search reads the caption: keyword title, one context line, CTA, 3-5 hashtags."""
    sc = v["script"]
    title = re.sub(r"\s*#shorts\b", "", sc.get("title", v["topic"]), flags=re.I).strip()
    tags = clean_tags(sc.get("tiktok_hashtags")) or clean_tags(sc.get("hashtags"))[:2]
    tags = list(dict.fromkeys(tags + ["#trending", "#explained"]))[:5]
    return "\n\n".join(p for p in [title, sc.get("description", "").split("\n")[0], sc.get("first_comment", ""),
                                   "Follow for tomorrow's trend 👀", cross_promo("tiktok"), " ".join(tags)] if p)[:2200]


def post_woop(platform: str, v: dict) -> str | None:
    """Cross-post through WoopSocial ('instagram' Reel or 'tiktok' video). None if that platform is switched off."""
    acc = cfg().get(platform) or {}
    if not (acc.get("enabled") and acc.get("project_id") and acc.get("account_id")):
        return None
    import publishers
    from common import CLIPS
    team_cfg = {"woopsocial": {"project_id": acc["project_id"], "key_env": acc.get("key_env", "WOOPSOCIAL_API_KEY_TREND"),
                               "accounts": {platform: acc["account_id"]}}}
    item = {"file": os.path.relpath(ROOT / v["file"], CLIPS), "woop_media": v.setdefault("woop_media", {}),
            "woop_posts": v.setdefault("woop_posts", {})}
    if platform == "instagram":
        return publishers._woop_post("Instagram", {"platform": "INSTAGRAM", "socialAccountId": acc["account_id"],
                                                   "postType": "REEL"}, instagram_caption(v), item, team_cfg)
    return publishers._woop_post("TikTok", {
        "platform": "TIKTOK", "socialAccountId": acc["account_id"], "postType": "VIDEO", "postMode": "DIRECT_POST",
        "privacyLevel": "PUBLIC_TO_EVERYONE", "allowComment": True, "allowDuet": True, "allowStitch": True,
        "autoAddMusic": False, "isBrandedContent": False, "isYourBrand": False}, tiktok_caption(v), item, team_cfg)


def post_instagram(v: dict) -> str | None:
    return post_woop("instagram", v)


# ---------------------------------------------------------------- health + auto-fix

AUTH_SIGNS = ("invalid_grant", "expired or revoked", "Not connected", "invalid_client", "unauthorized_client")
LIMIT_SIGNS = ("uploadLimitExceeded", "quotaExceeded", "Insufficient credits", "too many posts", "spam")


def set_health(s: dict, platform: str, ok: bool, error: str = "", fix: str = "") -> None:
    """Per-platform status shown on the TrendPulse Studio dashboard."""
    h = s.setdefault("health", {}).setdefault(platform, {})
    h["at"] = time.time()
    if ok:
        h.update(ok=True, last_ok=time.time(), error="", fix="")
    else:
        h.update(ok=False, error=error[:300], fix=fix, last_error_at=time.time())
        errs = s.setdefault("errors", [])
        errs.append({"at": time.time(), "platform": platform, "error": error[:200]})
        del errs[:-20]


def alert_once(s: dict, key: str, text: str, hours: float = 12) -> None:
    """Telegram alert, but the same problem at most once per `hours` (no spam every 30 min)."""
    sent = s.setdefault("alerts", {})
    if time.time() - sent.get(key, 0) > hours * 3600:
        sent[key] = time.time()
        write_json(STATE, s)
        telegram(text)


def youtube_fix(msg: str) -> str:
    if any(x in msg for x in AUTH_SIGNS):
        return "YouTube login expired: on the laptop run  python tools/trends/trends.py auth  and pick TrendPulse Daily"
    if any(x in msg for x in LIMIT_SIGNS):
        return "YouTube daily upload limit - it tries again tomorrow by itself"
    return "Will retry on the next run"


def upload_youtube(c: dict, v: dict) -> str:
    from googleapiclient.http import MediaFileUpload
    if not (TOKENS / c["token_file"]).exists():
        raise RuntimeError("Not connected: run trends.py auth")
    sc = v["script"]
    title = sc.get("title", v["topic"]).strip()
    if "#shorts" not in title.lower():
        title = f"{title[:90]} #Shorts"
    body = {"snippet": {"title": title[:100], "description": description(v), "categoryId": c["category_id"],
                        "tags": list(dict.fromkeys(sc.get("keywords", []) + sc.get("tags", [])))[:25],
                        "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": {"privacyStatus": c["privacy"], "selfDeclaredMadeForKids": False}}
    api = yt(c)
    res = api.videos().insert(part="snippet,status", body=body,
                              media_body=MediaFileUpload(str(ROOT / v["file"]), chunksize=-1, resumable=True)).execute()
    if sc.get("first_comment"):
        try:
            api.commentThreads().insert(part="snippet", body={"snippet": {"videoId": res["id"], "topLevelComment": {
                "snippet": {"textOriginal": sc["first_comment"]}}}}).execute()
        except Exception:  # noqa: BLE001
            pass
    return f"https://youtube.com/shorts/{res['id']}"


def send_platforms(c: dict, s: dict, v: dict, only: list[str] | None = None) -> list[str]:
    """Post one video to every platform it still needs. One platform failing never stops the others."""
    lines = []
    today = date.today().isoformat()
    for plat, name in (("youtube", "YouTube"), ("instagram", "Instagram"), ("tiktok", "TikTok")):
        if (only and plat not in only) or v.get("url" if plat == "youtube" else f"{plat}_url"):
            continue
        if plat != "youtube" and not (c.get(plat) or {}).get("enabled"):
            continue
        if s.get("health", {}).get(plat, {}).get("paused_day") == today:
            v[f"{plat}_error"] = f"skipped: {name} paused today"
            continue
        try:
            u = upload_youtube(c, v) if plat == "youtube" else post_woop(plat, v)
            if not u:
                continue
            v["url" if plat == "youtube" else f"{plat}_url"] = u
            v.pop(f"{plat}_error", None)
            set_health(s, plat, True)
            lines.append(f"{name}: {u}")
            log(f"{name}: {u}")
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            v[f"{plat}_error"] = msg[:300]
            fix = youtube_fix(msg) if plat == "youtube" else (
                "Daily limit - tries again tomorrow" if any(x in msg for x in LIMIT_SIGNS) else "Will retry on the next run")
            set_health(s, plat, False, msg, fix)
            if any(x in msg for x in LIMIT_SIGNS + AUTH_SIGNS):
                s["health"][plat]["paused_day"] = today
            lines.append(f"{name} failed: {msg[:120]}")
            log(f"{name} failed for {v['id']}: {msg[:200]}")
            alert_once(s, f"{plat}:{msg[:40]}", f"⚠️ TrendPulse {name}: {msg[:200]}\nFix: {fix}")
        write_json(STATE, s)
    return lines


def posted_anywhere(v: dict) -> bool:
    return bool(v.get("url") or v.get("instagram_url") or v.get("tiktok_url"))


def cleanup_files(c: dict, v: dict) -> None:
    if c.get("delete_posted", True):  # user rule: posted videos are not kept
        for p in (ROOT / v["file"]).parent.glob("*"):
            if p.suffix in (".mp4", ".jpg", ".mp3"):
                p.unlink(missing_ok=True)


def previews() -> int:
    """Upload each made-but-not-posted video once to the TrendPulse WoopSocial media library, so the phone app
    can play it (public CDN link). Posting to Instagram/TikTok later reuses the same upload."""
    acc = cfg().get("instagram") or cfg().get("tiktok") or {}
    if not acc.get("project_id"):
        return 0
    import publishers
    from common import CLIPS
    team = {"project_id": acc["project_id"], "key_env": acc.get("key_env", "WOOPSOCIAL_API_KEY_TREND")}
    s, done = state(), 0
    for v in s["videos"]:
        if v.get("status") != "ready" or not (ROOT / v.get("file", "-")).exists():
            continue
        item = {"file": os.path.relpath(ROOT / v["file"], CLIPS), "woop_media": v.setdefault("woop_media", {})}
        try:
            mid = publishers.woop_media_id(item, team)  # re-uploads if a storage clean-up deleted it
        except Exception as e:  # noqa: BLE001
            log(f"preview upload failed {v['id']}: {str(e)[:150]}")
            continue
        url = f"https://cdn.woopsocial.com/VIDEO/{mid}/original"
        if v.get("preview_url") != url:
            v["preview_url"], done = url, done + 1
    write_json(STATE, s)
    return done


def locked(fn, *a, **k):
    """Run fn while holding the engine lock, waiting (up to 25 min) for a running cycle/post to finish first.
    Two posting runs at once uploaded the same video twice and overwrote each other's state (2026-12-01)."""
    deadline = time.time() + 1500
    while LOCK.exists() and time.time() - LOCK.stat().st_mtime < 3600 and time.time() < deadline:
        time.sleep(10)
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(str(os.getpid()))
    try:
        return fn(*a, **k)
    finally:
        LOCK.unlink(missing_ok=True)


def skip(vid: str) -> str:
    """Owner said no to a made video: never post it, delete its files."""
    s = state()
    v = next((x for x in s["videos"] if x["id"] == vid), None)
    if not v or v.get("status") != "ready":
        return f"{vid}: not a ready video"
    v["status"], v["skipped_at"] = "skipped", time.time()
    write_json(STATE, s)
    cleanup_files({"delete_posted": True}, v)
    log(f"skipped {vid} (from the app)")
    return f"skipped {v['script'].get('title', vid)}"


def post(force: bool = False, vid: str | None = None) -> str | None:
    c, s = cfg(), state()
    today = date.today().isoformat()
    posted_today = [v for v in s["videos"] if v.get("posted_day") == today]
    if vid:  # "Post now" for one chosen video from the app: ignores the daily cap and the gap
        posted_today, force = [], True
    if len(posted_today) >= c["posts_per_day"]:
        return None
    if not force and posted_today:
        last = max(v.get("posted_at", 0) for v in posted_today)
        if time.time() - last < c["min_gap_minutes"] * 60:
            return None
    ready = [v for v in s["videos"] if v.get("status") == "ready" and (ROOT / v["file"]).exists()
             and (not vid or v["id"] == vid)]
    if not ready:
        return None
    v = ready[0]
    lines = send_platforms(c, s, v)
    if not posted_anywhere(v):
        if all("paused today" in str(v.get(f"{p}_error", "paused today")) for p in ("youtube", "instagram", "tiktok")):
            return None  # every platform is paused for today: keep the video ready for tomorrow
        v["status"], v["error"] = "failed", "; ".join(lines)[:300]
        v["retries"] = v.get("retries", 0) + 1
        write_json(STATE, s)
        raise RuntimeError("every platform failed: " + "; ".join(lines)[:300])
    v.update(status="posted", posted_at=time.time(), posted_day=today)
    write_json(STATE, s)
    if not any(v.get(f"{p}_error") for p in ("youtube", "instagram", "tiktok")):
        cleanup_files(c, v)
    url = v.get("url") or v.get("instagram_url") or v.get("tiktok_url")
    log(f"POSTED {v['id']}: {url}")
    telegram(f"📈 {c['channel_name']} posted: {v['script'].get('title', v['topic'])}\n" + "\n".join(lines)
             + f"\n({v['seconds']}s · {v.get('niche')})")
    return url


def doctor() -> list[str]:
    """Self-repair, every cycle: check each platform's login and retry what failed. Returns what it did."""
    c, s = cfg(), state()
    did = []
    # 1) YouTube login still alive?
    try:
        if (TOKENS / c["token_file"]).exists():
            yt(c).channels().list(part="id", mine=True).execute()
            h = s.get("health", {}).get("youtube", {})
            if not h.get("ok", True):
                if any(x in h.get("error", "") for x in AUTH_SIGNS):
                    h.pop("paused_day", None)
                set_health(s, "youtube", True)
                did.append("YouTube login works")
        else:
            set_health(s, "youtube", False, "Not connected", youtube_fix("Not connected"))
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if any(x in msg for x in AUTH_SIGNS):
            set_health(s, "youtube", False, msg, youtube_fix(msg))
            s["health"]["youtube"]["paused_day"] = date.today().isoformat()
            alert_once(s, "youtube-login", "⚠️ TrendPulse YouTube login expired - Instagram + TikTok keep posting.\n"
                       "Fix: on the laptop run  python tools/trends/trends.py auth  (pick TrendPulse Daily).", 12)
    # 2) Instagram / TikTok accounts still connected in WoopSocial?
    try:
        import publishers
        accs = publishers._woop("GET", "/social-accounts", (c.get("instagram") or {}).get("key_env", "WOOPSOCIAL_API_KEY_TREND"))
        items = accs if isinstance(accs, list) else (accs.get("socialAccounts") or accs.get("data") or [])
        by_id = {a.get("id"): a for a in items}
        for plat in ("instagram", "tiktok"):
            if not (c.get(plat) or {}).get("enabled"):
                continue
            acc = by_id.get((c.get(plat) or {}).get("account_id"))
            st = (acc or {}).get("status", "MISSING")
            s.setdefault("health", {}).setdefault(plat, {})["account_status"] = st
            if acc is None or str(st).upper() in ("DISCONNECTED", "EXPIRED", "REVOKED", "MISSING", "ERROR"):
                set_health(s, plat, False, f"WoopSocial account {st}", "Reconnect it in WoopSocial (TrendPulse login)")
                alert_once(s, f"{plat}-account", f"⚠️ TrendPulse {plat}: account is {st} in WoopSocial - reconnect it.", 12)
    except Exception as e:  # noqa: BLE001
        log(f"doctor: WoopSocial check failed: {str(e)[:120]}")
    # 3) retry platforms that failed on an already-posted video (max 3 tries within 2 days, file still on disk)
    today = date.today().isoformat()
    for v in s["videos"]:
        if v.get("status") != "posted" or not (ROOT / v.get("file", "-")).exists():
            continue
        todo = [p for p in ("youtube", "instagram", "tiktok") if v.get(f"{p}_error")
                and s.get("health", {}).get(p, {}).get("paused_day") != today]
        if not todo:
            continue
        if v.get("fix_tries", 0) >= 3 or time.time() - v.get("posted_at", 0) > 2 * 86400:
            cleanup_files(c, v)  # give up: don't keep the file forever
            continue
        v["fix_tries"] = v.get("fix_tries", 0) + 1
        lines = send_platforms(c, s, v, only=todo)
        did += [f"retry {v['id'][:24]}: {x}" for x in lines]
        if not any(v.get(f"{p}_error") for p in ("youtube", "instagram", "tiktok")):
            cleanup_files(c, v)
    # 4) a video where every platform failed gets another go (max 3)
    for v in s["videos"]:
        if v.get("status") == "failed" and v.get("retries", 0) < 3 and (ROOT / v.get("file", "-")).exists():
            v["status"] = "ready"
            did.append(f"requeued {v['id'][:24]}")
    s["doctor"] = {"at": time.time(), "did": did[-10:]}
    write_json(STATE, s)
    for d in did:
        log(f"doctor: {d}")
    return did



# ---------------------------------------------------------------- analytics

def stats() -> dict:
    """Views/likes/comments of every posted Short (YouTube API, 1 unit per 50 videos) + channel totals."""
    s = state()
    posted = [v for v in s["videos"] if v.get("url") and "/shorts/" in v["url"]]
    if not posted or not (TOKENS / cfg()["token_file"]).exists():
        return {}
    api = yt()
    ids = [v["url"].rsplit("/", 1)[-1] for v in posted]
    by_id = {}
    for i in range(0, len(ids), 50):
        for it in api.videos().list(part="statistics", id=",".join(ids[i:i + 50])).execute().get("items", []):
            st = it.get("statistics", {})
            by_id[it["id"]] = {"views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                               "comments": int(st.get("commentCount", 0))}
    for v in posted:
        v["stats"] = by_id.get(v["url"].rsplit("/", 1)[-1], v.get("stats", {}))
        v["stats_at"] = time.time()
    ch = api.channels().list(part="statistics", mine=True).execute().get("items", [{}])[0].get("statistics", {})
    s["channel_stats"] = {"subscribers": int(ch.get("subscriberCount", 0)), "views": int(ch.get("viewCount", 0)),
                          "videos": int(ch.get("videoCount", 0)), "at": time.time()}
    write_json(STATE, s)
    return s["channel_stats"]


def woop_views(platform: str) -> dict[str, int]:
    """Views per post URL on Instagram / TikTok from WoopSocial analytics (refreshed by WoopSocial ~daily)."""
    acc = cfg().get(platform.lower()) or {}
    if not acc.get("enabled"):
        return {}
    import publishers
    end = date.today()
    params = f"startDate={end - timedelta(days=60)}&endDate={end}&platform={platform}&limit=100"
    out, cursor = {}, ""
    for _ in range(10):
        r = publishers._woop("GET", f"/social-account-posts/analytics?{params}{cursor}",
                             acc.get("key_env", "WOOPSOCIAL_API_KEY_TREND"))
        for x in r.get("socialAccountPosts", []):
            if x.get("externalPostUrl"):
                out[x["externalPostUrl"].rstrip("/")] = int((x.get("metrics") or {}).get("views") or 0)
        nxt = r.get("nextCursor") or r.get("cursor")
        if not nxt:
            break
        cursor = f"&cursor={nxt}"
    return out


def growth_rules() -> str:
    """This week's rules from the weekly growth review (empty until the first review)."""
    g = state().get("growth") or {}
    rules = [r for r in g.get("rules", []) if isinstance(r, str)][:6]
    return ("\nTHIS WEEK'S GROWTH RULES (from our own numbers - follow them; they shape WHAT is said. The narration is"
            " spoken words only: never write stage directions, [Visual: ...] notes or on-screen labels into it):\n- "
            + "\n- ".join(rules)) if rules else ""


def _followers(acc: dict) -> dict:
    """Followers now + change over the last 7 days for one WoopSocial account (Instagram / TikTok)."""
    if not (acc.get("enabled") and acc.get("account_id")):
        return {}
    import publishers
    end, start = date.today(), date.today() - timedelta(days=8)
    a = publishers._woop("GET", f"/social-accounts/{acc['account_id']}/analytics?startDate={start}&endDate={end}",
                         acc.get("key_env", "WOOPSOCIAL_API_KEY_TREND"))
    pts = ((a.get("metrics") or {}).get("followers") or {}).get("points") or []
    now = pts[-1]["value"] if pts else 0
    return {"followers": now, "week_change": now - (pts[0]["value"] if pts else now)}


def growth(force: bool = False) -> dict:
    """Weekly growth review (every 7 days, from cycle): per platform views per post this week vs last week and
    follower change, best/worst videos, then the AI writes up to 6 concrete rules for next week's videos.
    The rules are used by write_script() automatically; the report goes to Telegram and the phone app."""
    c, s = cfg(), state()
    if not force and time.time() - (s.get("growth") or {}).get("at", 0) < 7 * 86400:
        return s.get("growth") or {}
    try:
        tune()  # refreshes views per video on all three platforms
    except Exception as e:  # noqa: BLE001
        log(f"growth: tune failed: {str(e)[:120]}")
    s = state()
    now, week = time.time(), 7 * 86400
    getters = {"youtube": lambda v: (v.get("stats") or {}).get("views"), "instagram": lambda v: v.get("ig_views"),
               "tiktok": lambda v: v.get("tt_views")}
    report, lines = {}, []
    for plat, get in getters.items():
        def avg(lo, hi):
            xs = [get(v) for v in s["videos"] if v.get("posted_at") and lo <= v["posted_at"] < hi and get(v) is not None]
            return (round(sum(xs) / len(xs)) if xs else None), len(xs)
        this, n1 = avg(now - week, now - 86400)  # videos younger than a day haven't had their views yet
        last, n2 = avg(now - 2 * week, now - week)
        report[plat] = {"views_per_post": this, "posts": n1, "last_week": last, "last_week_posts": n2}
    report["youtube"]["followers"] = (s.get("channel_stats") or {}).get("subscribers")
    for plat in ("instagram", "tiktok"):
        try:
            report[plat].update(_followers(c.get(plat) or {}))
        except Exception as e:  # noqa: BLE001
            log(f"growth: {plat} followers failed: {str(e)[:120]}")
    ranked = []
    for v in s["videos"]:
        if v.get("posted_at", 0) < now - 2 * week:
            continue
        sc = {p: g(v) for p, g in getters.items() if g(v) is not None}
        if sc:
            ranked.append({"title": v["script"].get("title", v["topic"])[:90], "niche": v.get("niche"),
                           "seconds": v.get("seconds"), "hook": v["script"].get("hook_text", ""), **sc})
    prev = (s.get("growth") or {}).get("rules", [])
    try:
        out = ai_json(
            "You are the growth lead of TrendPulse, a faceless 'trends explained' channel posting the SAME video to "
            "YouTube Shorts, Instagram Reels and TikTok. Be blunt and specific. Only suggest things the video/script/"
            "caption generator can do (topic choice, hook wording, length, pacing, on-screen text, CTA, niche focus, "
            "series format) - plus at most 2 'owner_todo' items a human must do once (e.g. profile photo).",
            f"""NUMBERS (views per post; followers):
{json.dumps(report, indent=1)}
VIDEOS LAST 2 WEEKS (views per platform):
{json.dumps(sorted(ranked, key=lambda x: -(x.get('youtube') or 0))[:30], ensure_ascii=False)}
LAST WEEK'S RULES: {json.dumps(prev, ensure_ascii=False)}
Followers convert from a clear identity: one recognisable series/promise, a reason to follow at the end, consistent look.
Return JSON: {{"summary": "3 sentences: what grew, what didn't, why",
 "per_platform": {{"youtube": "one fix", "instagram": "one fix", "tiktok": "one fix"}},
 "rules": ["max 6 script rules for next week, each one line, concrete (keep last week's ones that worked)"],
 "owner_todo": ["max 2"]}}""")
    except Exception as e:  # noqa: BLE001
        log(f"growth: AI failed: {str(e)[:150]}")
        out = {"summary": "", "rules": prev, "per_platform": {}, "owner_todo": []}
    g = {"at": now, "report": report, "summary": out.get("summary", ""), "per_platform": out.get("per_platform", {}),
         "rules": [r for r in out.get("rules", []) if isinstance(r, str)][:6] or prev,
         "owner_todo": out.get("owner_todo", [])[:2]}
    s = state()
    s["growth"] = g
    hist = s.setdefault("growth_history", [])
    hist.append({"at": now, "report": report})
    del hist[:-12]
    write_json(STATE, s)
    def fmt(p):
        r = report[p]
        ch = f" ({'+' if (r.get('week_change') or 0) >= 0 else ''}{r.get('week_change')} this week)" if "week_change" in r else ""
        return f"{p}: {r['views_per_post'] or 0} views/post (last week {r['last_week'] or 0}), followers {r.get('followers', '?')}{ch}"
    log("growth review: " + " | ".join(fmt(p) for p in getters))
    telegram(f"📊 {c['channel_name']} weekly growth\n" + "\n".join(fmt(p) for p in getters) + f"\n\n{g['summary']}\n\n"
             + "Next week:\n• " + "\n• ".join(g["rules"]) + ("\n\nYou: " + "; ".join(g["owner_todo"]) if g["owner_todo"] else ""))
    return g


def tune() -> dict:
    """Self-tuning, once a day: reads each video's views on YouTube, Instagram and TikTok and adapts the engine.
    Each platform is normalised by its own average (so YouTube's bigger numbers don't drown IG/TikTok), then:
      - video length: the best-performing length gets an extra turn in the rotation (all lengths stay in, to keep testing)
      - niches: best and worst niches go into the trend-picking prompt (favour / avoid)
      - posts per day: up 1 when recent videos beat the earlier ones, down 1 when they clearly drop (3..max)
    Needs at least 6 posted videos older than a day; before that it only collects numbers."""
    c, s = cfg(), state()
    try:
        stats()
        s = state()
    except Exception as e:  # noqa: BLE001
        log(f"tune: YouTube stats failed: {str(e)[:120]}")
    for plat, field, key in (("INSTAGRAM", "instagram_url", "ig_views"), ("TIKTOK", "tiktok_url", "tt_views")):
        try:
            views = woop_views(plat)
        except Exception as e:  # noqa: BLE001
            log(f"tune: {plat} views failed: {str(e)[:120]}")
            continue
        for v in s["videos"]:
            u = (v.get(field) or "").rstrip("/")
            if u and u in views:
                v[key] = views[u]
    write_json(STATE, s)  # save the views now: the end of tune() re-reads state and used to drop them
    old = [v for v in s["videos"] if v.get("status") == "posted" and time.time() - v.get("posted_at", 0) > 86400]
    plats = {"youtube": lambda v: (v.get("stats") or {}).get("views"), "instagram": lambda v: v.get("ig_views"),
             "tiktok": lambda v: v.get("tt_views")}
    avg = {}
    for p, get in plats.items():
        vals = [get(v) for v in old if get(v) is not None]
        avg[p] = {"avg": round(sum(vals) / len(vals), 1) if vals else None, "posts": len(vals),
                  "best": max(vals) if vals else None}

    # Instagram counts double: the owner wants TrendPulse to learn what works on Instagram Reels (2026-11-29)
    weight = {"youtube": 1.0, "instagram": float(c.get("instagram_weight", 2.0)), "tiktok": 1.0}

    def score(v):  # 1.0 = an average video, weighted over the platforms we have numbers for
        parts = [(get(v) / avg[p]["avg"], weight[p]) for p, get in plats.items() if get(v) is not None and avg[p]["avg"]]
        return sum(x * w for x, w in parts) / sum(w for _, w in parts) if parts else None

    t = {"at": time.time(), "platforms": avg, "posts_measured": len(old), "changes": [], "status": "collecting"}
    scored = [(v, score(v)) for v in old]
    scored = [(v, x) for v, x in scored if x is not None]
    if len(scored) < c.get("tune_min_posts", 6):
        t["note"] = f"collecting data: {len(scored)}/{c.get('tune_min_posts', 6)} videos measured"
        s["tune"] = t
        write_json(STATE, s)
        log(f"tune: {t['note']}")
        return t
    t["status"] = "tuning"

    def group(keyf):
        g: dict = {}
        for v, x in scored:
            g.setdefault(keyf(v), []).append(x)
        return {k: round(sum(xs) / len(xs), 2) for k, xs in g.items() if k is not None}

    base = c.get("base_durations") or sorted(set(c["durations"]))
    by_len = group(lambda v: min(base, key=lambda b: abs(b - (v.get("seconds") or b))))
    if by_len:
        best = max(by_len, key=by_len.get)
        new = base + [best]
        if new != c["durations"]:
            t["changes"].append(f"lengths {c['durations']} -> {new} ({best}s videos do best)")
            set_cfg(durations=new, base_durations=base)
    t["by_length"] = by_len
    by_niche = group(lambda v: str(v.get("niche") or "").lower())
    ranked = sorted(by_niche, key=by_niche.get, reverse=True)
    t["by_niche"] = by_niche
    t["favour"] = [n for n in ranked if by_niche[n] >= 1.0][:4]
    t["avoid"] = [n for n in ranked if by_niche[n] < 0.5 and len([1 for v, _ in scored if str(v.get("niche") or "").lower() == n]) >= 2]
    # posts per day: compare the newest third with the rest
    scored.sort(key=lambda vx: vx[0].get("posted_at", 0))
    k = max(2, len(scored) // 3)
    recent = sum(x for _, x in scored[-k:]) / k
    earlier = sum(x for _, x in scored[:-k]) / max(1, len(scored) - k)
    ppd, mx = c["posts_per_day"], c.get("max_posts_per_day", 5)
    if recent >= earlier * 1.1 and ppd < mx:
        set_cfg(posts_per_day=ppd + 1)
        t["changes"].append(f"posts/day {ppd} -> {ppd + 1} (recent videos up {recent / max(earlier, .01):.1f}x)")
    elif recent < earlier * 0.6 and ppd > 3:
        set_cfg(posts_per_day=ppd - 1)
        t["changes"].append(f"posts/day {ppd} -> {ppd - 1} (recent videos down; fewer, better posts)")
    t["trend"] = {"recent": round(recent, 2), "earlier": round(earlier, 2)}
    s = state()
    s["tune"] = t
    write_json(STATE, s)
    msg = (f"🧠 {c['channel_name']} self-tuning\n"
           + "\n".join(f"{p}: avg {a['avg']} views ({a['posts']} posts)" for p, a in avg.items() if a["avg"] is not None)
           + f"\nFavour: {', '.join(t['favour']) or '-'} · Avoid: {', '.join(t['avoid']) or '-'}\n"
           + ("Changed: " + "; ".join(t["changes"]) if t["changes"] else "No setting changes today."))
    log(msg.replace("\n", " | "))
    telegram(msg)
    return t


# ---------------------------------------------------------------- engine

def cycle(force: bool = False) -> None:
    c = cfg()
    if not c["enabled"] and not force:
        return
    if LOCK.exists() and time.time() - LOCK.stat().st_mtime < 3600:
        log("cycle already running - skipped")
        return
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(str(os.getpid()))
    try:
        s = state()
        if time.time() - s.get("scanned_at", 0) > c["scan_every_hours"] * 3600:
            scan()
        if time.time() - (state().get("channel_stats") or {}).get("at", 0) > 3600:
            try:
                stats()
            except Exception as e:  # noqa: BLE001
                log(f"stats failed: {str(e)[:120]}")
        if state().get("tune", {}).get("at", 0) < time.time() - 86400:
            try:
                tune()
            except Exception as e:  # noqa: BLE001
                log(f"tune failed: {str(e)[:150]}")
        s = state()
        lost = [v for v in s["videos"] if v.get("status") == "ready" and not (ROOT / v.get("file", "-")).exists()]
        for v in list(lost):  # in the cloud each run starts with an empty disk: fetch the video back from its preview
            if v.get("preview_url"):
                try:
                    r = requests.get(v["preview_url"], timeout=120)
                    if r.ok and len(r.content) > 100_000:
                        (ROOT / v["file"]).parent.mkdir(parents=True, exist_ok=True)
                        (ROOT / v["file"]).write_bytes(r.content)
                        lost.remove(v)
                        continue
                except requests.RequestException:
                    pass
            v["status"] = "lost"
        if lost:
            write_json(STATE, s)
        ready = sum(1 for v in state()["videos"] if v.get("status") == "ready")
        keep = c["keep_ready"]  # cloud too: ready videos wait in the WoopSocial media library (preview_url)
        if ready < keep:
            make(keep - ready)
        try:
            doctor()
        except Exception as e:  # noqa: BLE001
            log(f"doctor failed: {str(e)[:150]}")
        try:
            previews()
        except Exception as e:  # noqa: BLE001
            log(f"previews failed: {str(e)[:150]}")
        try:
            growth()  # weekly: does nothing until 7 days after the last review
        except Exception as e:  # noqa: BLE001
            log(f"growth failed: {str(e)[:150]}")
        h = datetime.now().hour
        if c["post_hours"][0] <= h < c["post_hours"][1] or force:
            try:
                post()
            except Exception as e:  # noqa: BLE001
                log(f"post failed: {e}")
                alert_once(state(), "post-all-failed", f"⚠️ {c['channel_name']} post failed: {str(e)[:300]}", 6)
    finally:
        LOCK.unlink(missing_ok=True)


def status() -> dict:
    c, s = cfg(), state()
    today = date.today().isoformat()
    vids = s["videos"]
    return {"enabled": c["enabled"], "channel": c["channel_name"],
            "connected": (TOKENS / c["token_file"]).exists(),
            "posted_today": sum(1 for v in vids if v.get("posted_day") == today), "per_day": c["posts_per_day"],
            "ready": sum(1 for v in vids if v.get("status") == "ready"),
            "posted_total": sum(1 for v in vids if v.get("status") == "posted"),
            "failed": sum(1 for v in vids if v.get("status") == "failed"),
            "top_topics": [t["topic"] for t in s["topics"] if t["key"] not in s["used"]][:5],
            "last_posts": [v.get("url") for v in vids if v.get("url")][-3:]}


def status_text() -> str:
    st = status()
    lines = [f"📈 {st['channel']}: {'▶ RUNNING' if st['enabled'] else '⏸ STOPPED'}",
             f"YouTube connected: {'yes' if st['connected'] else 'NO - run trends.py auth on the laptop'}",
             f"Posted today: {st['posted_today']}/{st['per_day']} · ready: {st['ready']} · total posted: {st['posted_total']}"
             + (f" · failed: {st['failed']}" if st["failed"] else "")]
    if st["top_topics"]:
        lines.append("Next trends: " + "; ".join(st["top_topics"]))
    if st["last_posts"]:
        lines.append("Latest: " + " ".join(st["last_posts"]))
    return "\n".join(lines)


def main() -> None:
    load_env()
    VIDS.mkdir(parents=True, exist_ok=True)
    (ROOT / "clipping" / "clips").mkdir(parents=True, exist_ok=True)  # uploads use paths relative to it (cloud disk has none)
    a = sys.argv[1:] or ["status"]
    cmd = a[0]
    if cmd == "auth":
        auth()
    elif cmd == "start":
        set_cfg(enabled=True)
        log("engine STARTED")
        print(status_text())
        cycle()
    elif cmd == "stop":
        set_cfg(enabled=False)
        log("engine STOPPED")
        print(status_text())
    elif cmd == "cycle":
        cycle(force="--force" in a)
    elif cmd == "scan":
        for t in scan()[:12]:
            print(f"{t.get('score')}  [{t.get('niche')}] {t['topic']} - {t.get('angle')}")
    elif cmd == "make":
        print(f"made {locked(make, int(a[1]) if len(a) > 1 else 1)}")
    elif cmd == "post":
        vid = a[1] if len(a) > 1 else None
        print(locked(post, force=True, vid=vid) or "nothing posted (daily cap reached or no ready video)")
    elif cmd == "skip":
        print(locked(skip, a[1]))
    elif cmd == "growth":
        print(json.dumps(locked(growth, force=True), indent=1, ensure_ascii=False))
    elif cmd == "previews":
        print(f"{locked(previews)} previews uploaded")
    elif cmd == "doctor":
        print(json.dumps(doctor(), indent=1, ensure_ascii=False))
    elif cmd == "stats":
        print(json.dumps(stats(), indent=2))
    elif cmd == "tune":
        print(json.dumps(locked(tune), indent=2))
    elif cmd == "status":
        print(json.dumps(status(), indent=2) if "--json" in a else status_text())
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
