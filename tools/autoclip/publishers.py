"""Posting to YouTube Shorts and X, plus the one-time login for each.

Logins happen in YOUR browser with the official sign-in pages. Jarvis never sees your
passwords; it only stores the access tokens the platforms hand back (clipping/.tokens/).
"""

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.parse
from pathlib import Path

import requests

from common import CLIPS, TOKENS, log, read_token, write_token


# ---------- post text (with credit + cross-promotion) ----------

def credit(item: dict) -> str:
    if item.get("series") == "niche":  # our own niche shorts: nobody to credit
        return ""
    who = item.get("handle") or item.get("creator", "")
    return f"🎥 Credit: {who}" if who else ""


def promo(cfg: dict, exclude: str) -> str:
    names = {"youtube": "YouTube", "x": "X", "instagram": "Instagram", "facebook": "Facebook", "tiktok": "TikTok"}
    on = cfg.get("platforms", {})
    links = [f"{names.get(p, p.title())}: {h}" for p, h in cfg.get("profiles", {}).items()
             if h and p != exclude and on.get(p, True)]
    return "More clips → " + " | ".join(links) if links else ""


def campaign_bits(item: dict, cfg: dict) -> tuple[str, list[str], str]:
    """(disclosure, required hashtags, mention) for paid-campaign clips; empty for normal clips."""
    c = item.get("campaign")
    if not c:
        return "", [], ""  # niche shorts' own tags (#GTA5 ...) are used as preferred tags in platform_tags
    mention = c.get("mention", "")
    if mention.lower() == (item.get("handle") or "").lower():  # already in the credit line
        mention = ""
    return cfg["disclosure"], c.get("hashtags", []), mention


def tag_list(required: list[str], generic: list[str]) -> list[str]:
    seen, out = set(), []
    for t in required + generic:
        if t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out


# Per-platform style (config "platform_style" overrides these). Each platform ranks short videos better with a
# few targeted tags than with 20 generic ones; campaign-required tags always come first and are never cut.
STYLE = {
    "youtube": {"tags": ["#GTA6", "#GTAVI", "#GTA6Gameplay"], "max": 3,
                "cta": "Subscribe for daily GTA 6 clips 🔔",
                "comment": "Would you have done the same in GTA 6? 👇 Comment what clip we should post next!"},
    "instagram": {"tags": ["#GTA6", "#GTA6Clips", "#GTAVI", "#GTA6Gameplay", "#Gaming"], "max": 5,
                  "cta": "Follow for daily GTA 6 moments 🎮 Send this to a friend who needs GTA 6"},
    "tiktok": {"tags": ["#GTA6", "#GTA6Clips", "#GTAVI", "#Gaming"], "max": 5,
               "cta": "Follow for part 2 👀"},
    "facebook": {"tags": ["#GTA6", "#GTAVI", "#Gaming"], "max": 3,
                 "cta": "Would you do this in GTA 6? 👇 Follow Vice City Drops for daily GTA 6 clips",
                 "cta_facts": "Which GTA is your favourite? 👇 Follow Vice City Drops for daily GTA 6 facts"},
    # X: 1-2 relevant hashtags reach more than many; topic tag + #GTA6 (campaign tags always kept)
    "x": {"tags": ["#GTA6"], "max": 2, "cta": ""},
}


def style(cfg: dict, platform: str) -> dict:
    return {**STYLE[platform], **((cfg.get("platform_style") or {}).get(platform) or {})}


# Sized hashtag sets for Instagram/TikTok reach (ig-hashtag-strategist, 2026-11-22): 3-5 tags, mostly niche
# tags a small account can rank in, one mid, one broad label. Niche/mid rotate per clip so posts don't repeat
# one block (identical sets read as automation). Verify post counts in the app's search now and then.
SIZED = {
    "niche": ["#GTA6Clips", "#GTA6Moments", "#GTA6Funny", "#GTA6Highlights", "#GTAVIClips", "#GTA6Streamers"],
    "mid": ["#GTA6Gameplay", "#GTAVI", "#GTA6Memes"],
    "broad": "#GTA6",
}


# Topic tags (ig-hashtag-strategist step 2 "extract topics", 2026-11-24). Trending GTA 6 topics from the vidIQ
# research (clipping/vidiq_research.md): police chases, crash physics, bugs/glitches, NPC reactions, in-game jobs,
# Lucia & Jason, cars, radio. A clip whose title/caption matches gets that topic's niche tag + search keyword.
TOPICS = [
    (r"police|cops?|wanted|heat|chase|arrest|busted", "#GTA6Police", "GTA 6 police"),
    (r"crash|physics|ragdoll|wreck", "#GTA6Physics", "GTA 6 crash physics"),
    (r"glitch|bug|broke|broken", "#GTA6Glitch", "GTA 6 glitches"),
    (r"\bnpcs?\b|neighbou?r|pedestrian|stranger|creepy", "#GTA6NPC", "GTA 6 NPC reactions"),
    (r"\bjob\b|work|heist|robbery|rob\b", "#GTA6Heist", "GTA 6 heist"),
    (r"lucia|jason", "#GTA6Lucia", "GTA 6 Lucia and Jason"),
    (r"\bcars?\b|engine|drive|driving|supercar|bike|boat", "#GTA6Cars", "GTA 6 cars"),
    (r"radio|song|music", "#GTA6Radio", "GTA 6 radio"),
    (r"secret|easter egg|hidden", "#GTA6Secrets", "GTA 6 secrets"),
    (r"scuba|dive|diving|beach|ocean|swim", "#GTA6ViceCity", "GTA 6 Vice City beach"),
]
# Facts / comparison shorts (series "niche"): their own sized set
NICHE_SERIES = {"niche": ["#GTA6vsGTA5", "#GTA6Facts", "#GTA6Details"], "mid": ["#GTA6News", "#GTAVI"], "broad": "#GTA6"}


def topic_of(item: dict) -> tuple[str, str] | None:
    import re
    text = f"{item.get('title', '')} {item.get('hook', '')} {item.get('caption', '')}".lower()
    for pat, tag, kw in TOPICS:
        if re.search(pat, text):
            return tag, kw
    return None


def _pick(pool: list[str], key: str, n: int = 1) -> list[str]:
    import zlib
    i = zlib.crc32(key.encode()) % len(pool)
    return [pool[(i + k) % len(pool)] for k in range(n)]


def sized_tags(item: dict, required: list[str]) -> list[str]:
    """required (campaign) + creator-clips niche tag + rotating niche + rotating mid + one broad, max 5."""
    key = item.get("id", item.get("title", ""))
    if item.get("series") == "niche":
        pool = NICHE_SERIES
        topic = topic_of(item)
        tags = ([topic[0]] if topic else []) + _pick(pool["niche"], key, 2) + _pick(pool["mid"], key) + [pool["broad"]]
        return tag_list(required, tags)[:max(5, len(required))]
    creator = "".join(ch for ch in (item.get("creator") or "") if ch.isalnum())
    own = [f"#{creator}Clips"] if item.get("campaign") and creator else []
    topic = topic_of(item)
    own += [topic[0]] if topic else []
    niche = _pick(SIZED["niche"], key, max(1, 3 - len(own)))
    return tag_list(required, own + niche + _pick(SIZED["mid"], key) + [SIZED["broad"]])[:max(5, len(required))]


def search_keywords(item: dict) -> str:
    """One plain keyword line: Instagram/TikTok search reads caption words, not just hashtags (keyword-first rule)."""
    topic = topic_of(item)
    if item.get("series") == "niche":
        return " · ".join(([topic[1]] if topic else []) + ["GTA 6 vs GTA 5", "Grand Theft Auto 6", "GTA VI news"])
    who = item.get("creator") if item.get("campaign") else ""
    words = [f"{who} GTA 6 clips" if who else "GTA 6 clips"] + ([topic[1]] if topic else []) + ["GTA 6 gameplay", "GTA VI best moments"]
    return " · ".join(words)


def platform_tags(cfg: dict, platform: str, required: list[str], item: dict | None = None) -> list[str]:
    """Campaign-required tags (never cut), then the clip's own topic tags, then the platform's tags, capped."""
    if platform in ("instagram", "tiktok", "facebook") and item:
        return sized_tags(item, required)
    st = style(cfg, platform)
    topic = topic_of(item) if item else None
    own = ([topic[0]] if topic else []) + [t for t in (item or {}).get("hashtags", []) if t.lower() != "#shorts"]
    return tag_list(required, own + st["tags"])[:max(st["max"], len(required))]


def youtube_text(item: dict, cfg: dict) -> tuple[str, str]:
    disclosure, required, mention = campaign_bits(item, cfg)
    title = item["title"].strip()
    extra = " ".join(required[:2] + ([] if "#shorts" in title.lower() else ["#Shorts"]))
    title = f"{title[:100 - len(extra) - 1]} {extra}".strip()
    # YouTube shows the first 3 hashtags of the description above the title
    tags = platform_tags(cfg, "youtube", required, item)
    desc = "\n\n".join(x for x in [disclosure, item.get("caption", ""), " ".join(filter(None, [credit(item), mention])),
                                   style(cfg, "youtube")["cta"], promo(cfg, "youtube"), " ".join(tags)] if x)
    return title[:100], desc[:4900]


def youtube_keywords(item: dict, cfg: dict) -> list[str]:
    """Search keywords for the hidden YouTube tags field (no #): topic + creator."""
    # vidIQ 2026-11-20: biggest / fastest-growing GTA 6 searches (gameplay +1209%, secrets +2085%, lucia low competition)
    words = ["GTA 6", "GTA VI", "GTA 6 gameplay", "GTA 6 funny moments", "GTA 6 clips", "Grand Theft Auto 6",
             "GTA 6 secrets", "GTA 6 Lucia", "GTA 6 Vice City", "Vice City", "Leonida"]
    topic = topic_of(item)
    if topic:
        words.insert(2, topic[1])
    if item.get("creator") and item.get("series") != "niche":
        words += [item["creator"], f"{item['creator']} GTA 6"]
    return list(dict.fromkeys(words))


X_MAX = 270  # X allows 280 "weighted" characters


def _xlen(s: str) -> int:
    """X counts emoji and most symbols outside basic Latin as 2 characters."""
    return sum(1 if ord(ch) < 0x1100 else 2 for ch in s)


def x_text(item: dict, cfg: dict) -> str:
    """X post: hook title, one plain keyword line (X search matches words), credit, then 1-2 hashtags
    (campaign tags always kept + topic tag/#GTA6). Cross-promo line only if room is left."""
    disclosure, required, mention = campaign_bits(item, cfg)
    head = f"{disclosure} " if disclosure else ""
    topic = topic_of(item)
    base = ["GTA 6 vs GTA 5", "GTA 6 facts"] if item.get("series") == "niche" else ["GTA 6 gameplay", "Grand Theft Auto 6"]
    kw = " · ".join(([topic[1]] if topic else []) + base)
    own =[t for t in platform_tags(cfg, "x", [], item) if t.lower() not in {r.lower() for r in required}]
    tags = list(required)
    for t in own:  # campaign tags + at most 2 own tags, all must fit
        if len(tags) >= len(required) + 2:
            break
        tags.append(t)
    credit_line = " ".join(filter(None, [credit(item), mention]))
    parts = [head + item["title"].strip(), kw, credit_line, " ".join(tags)]
    while True:
        text = "\n\n".join(p for p in parts if p)
        if _xlen(text) <= X_MAX:
            break
        if parts[1]:  # the keyword line goes first, then extra own tags; campaign parts are never cut
            parts[1] = ""
        elif len(tags) > len(required):
            tags.pop(); parts[3] = " ".join(tags)
        else:
            break
    promo_line = promo(cfg, "x")
    if promo_line and _xlen(text) + _xlen(promo_line) + 2 <= X_MAX:
        text += "\n\n" + promo_line
    return text.strip()[:280]


# ---------- YouTube ----------

# force-ssl = edit our own videos' descriptions/tags and post the engagement comment (granted 2026-11-20)
YT_SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly",
             "https://www.googleapis.com/auth/youtube.force-ssl"]
YT_FORCE_SSL = YT_SCOPES[2]
YT_SECRET = TOKENS / "youtube_client_secret.json"


def auth_youtube() -> None:
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not YT_SECRET.exists():
        raise SystemExit(f"First download your OAuth client file from Google Cloud and save it as:\n  {YT_SECRET}\n"
                         "(See tools/autoclip/SETUP.md, YouTube section.)")
    flow = InstalledAppFlow.from_client_secrets_file(str(YT_SECRET), YT_SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent")
    (TOKENS / "youtube.json").write_text(creds.to_json(), encoding="utf-8")
    log("YouTube connected.")


def _yt():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    f = TOKENS / "youtube.json"
    creds = Credentials.from_authorized_user_file(str(f))  # the scopes this token was actually granted
    if not creds.valid:
        creds.refresh(Request())
        f.write_text(creds.to_json(), encoding="utf-8")
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    # Safety: the GTA clips may only go to the ViceCityDrops channel. On 2026-11-29 a reconnect picked
    # "Kerala to Germany" by mistake - refuse to upload anywhere else.
    global _YT_CHECKED
    if not _YT_CHECKED:
        ch = yt.channels().list(part="snippet", mine=True).execute().get("items", [])
        title = ch[0]["snippet"]["title"] if ch else "?"
        if "vicecity" not in title.lower().replace(" ", ""):
            raise RuntimeError(f"YouTube login is for '{title}', not ViceCityDrops - reconnect with 'autoclip.py auth youtube' and pick ViceCityDrops")
        _YT_CHECKED = True
    return yt


_YT_CHECKED = False


def yt_can_edit() -> bool:
    try:
        return YT_FORCE_SSL in json.loads((TOKENS / "youtube.json").read_text(encoding="utf-8")).get("scopes", [])
    except Exception:  # noqa: BLE001
        return False


def yt_comment(video_id: str, cfg: dict) -> None:
    """Growth: a question comment under each new Short (comments are a strong reach signal)."""
    text = style(cfg, "youtube").get("comment")
    if not text or not yt_can_edit():
        return
    try:
        _yt().commentThreads().insert(part="snippet", body={"snippet": {
            "videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": text}}}}).execute()
    except Exception as e:  # noqa: BLE001 - a comment must never fail the upload
        log(f"YouTube comment failed for {video_id}: {str(e)[:150]}")


def yt_refresh_old(cfg: dict) -> int:
    """Rewrite the description + tags of Shorts we already posted with today's per-platform hashtags.
    Titles are kept (changing them resets nothing but confuses viewers)."""
    from common import load_queue
    yt, done = _yt(), 0
    for c in load_queue()["clips"]:
        url = ((c.get("posted") or {}).get("youtube") or {}).get("url", "")
        vid = url.rsplit("/", 1)[-1] if "/shorts/" in url else ""
        if not vid:
            continue
        try:
            items = yt.videos().list(part="snippet", id=vid).execute().get("items", [])
            if not items:
                continue
            sn = items[0]["snippet"]
            _, desc = youtube_text(c, cfg)
            body = {"id": vid, "snippet": {"title": sn["title"], "categoryId": sn.get("categoryId", "20"),
                                           "description": desc, "tags": youtube_keywords(c, cfg)}}
            yt.videos().update(part="snippet", body=body).execute()
            done += 1
            log(f"YouTube refreshed {vid}: {sn['title'][:60]}")
        except Exception as e:  # noqa: BLE001
            log(f"YouTube refresh failed for {vid}: {str(e)[:150]}")
    return done


def post_youtube(item: dict, cfg: dict) -> str:
    from googleapiclient.http import MediaFileUpload

    title, desc = youtube_text(item, cfg)
    body = {
        "snippet": {"title": title, "description": desc, "categoryId": "20",  # 20 = Gaming
                    "tags": youtube_keywords(item, cfg)},
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
    }
    req = _yt().videos().insert(part="snippet,status", body=body,
                                media_body=MediaFileUpload(str(CLIPS / item["file"]), chunksize=-1, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    yt_comment(resp["id"], cfg)
    return f"https://youtube.com/shorts/{resp['id']}"


# ---------- X (Twitter) ----------

X_API = "https://api.x.com/2"
X_SCOPES = "tweet.read tweet.write users.read media.write offline.access"


def _x_basic_auth():
    cid, secret = os.environ.get("X_CLIENT_ID"), os.environ.get("X_CLIENT_SECRET")
    return (cid, secret) if secret else None


def auth_x() -> None:
    cid = os.environ.get("X_CLIENT_ID")
    redirect = os.environ.get("X_REDIRECT_URI", "http://127.0.0.1:3003/callback")
    if not cid:
        raise SystemExit("Add X_CLIENT_ID (and X_CLIENT_SECRET) to .env.local first. See tools/autoclip/SETUP.md.")
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    url = "https://x.com/i/oauth2/authorize?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": cid, "redirect_uri": redirect, "scope": X_SCOPES,
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
    })
    print("\n1) Open this link, sign in to your X account and click Authorize:\n\n" + url)
    print("\n2) Your browser then goes to a page that may not load. That's fine.")
    pasted = input("   Copy the WHOLE address from the address bar and paste it here: ").strip()
    params = urllib.parse.parse_qs(urllib.parse.urlparse(pasted).query)
    if params.get("state", [""])[0] != state or "code" not in params:
        raise SystemExit("That address didn't contain a valid login code. Run the command again.")
    data = {"grant_type": "authorization_code", "code": params["code"][0], "redirect_uri": redirect,
            "code_verifier": verifier, "client_id": cid}
    r = requests.post(f"{X_API}/oauth2/token", data=data, auth=_x_basic_auth(), timeout=30)
    r.raise_for_status()
    _save_x(r.json())
    log("X connected.")


def _save_x(tok: dict) -> None:
    old = read_token("x") or {}
    write_token("x", {"access_token": tok["access_token"],
                      "refresh_token": tok.get("refresh_token", old.get("refresh_token")),
                      "expires_at": time.time() + int(tok.get("expires_in", 7200)) - 120})


def _x_token() -> str:
    tok = read_token("x")
    if time.time() < tok["expires_at"]:
        return tok["access_token"]
    r = requests.post(f"{X_API}/oauth2/token", auth=_x_basic_auth(), timeout=30, data={
        "grant_type": "refresh_token", "refresh_token": tok["refresh_token"], "client_id": os.environ["X_CLIENT_ID"]})
    if not r.ok:
        raise RuntimeError(f"X login expired - run: Connect-Accounts.bat x  ({r.text[:150]})")
    _save_x(r.json())
    return read_token("x")["access_token"]


def post_x(item: dict, cfg: dict) -> str:
    h = {"Authorization": f"Bearer {_x_token()}"}
    path = CLIPS / item["file"]
    size = path.stat().st_size

    r = requests.post(f"{X_API}/media/upload/initialize", headers=h, timeout=60,
                      json={"media_type": "video/mp4", "total_bytes": size, "media_category": "tweet_video"})
    r.raise_for_status()
    media_id = r.json()["data"]["id"]

    with open(path, "rb") as f:
        for i, chunk in enumerate(iter(lambda: f.read(4 * 1024 * 1024), b"")):
            r = requests.post(f"{X_API}/media/upload/{media_id}/append", headers=h, timeout=300,
                              data={"segment_index": i}, files={"media": ("clip.mp4", chunk, "video/mp4")})
            r.raise_for_status()

    r = requests.post(f"{X_API}/media/upload/{media_id}/finalize", headers=h, timeout=60)
    r.raise_for_status()
    info = r.json().get("data", {}).get("processing_info")
    deadline = time.time() + 600
    while info and info.get("state") in ("pending", "in_progress") and time.time() < deadline:
        time.sleep(info.get("check_after_secs", 5))
        r = requests.get(f"{X_API}/media/upload", headers=h, timeout=60,
                         params={"media_id": media_id, "command": "STATUS"})
        r.raise_for_status()
        info = r.json().get("data", {}).get("processing_info")
    if info and info.get("state") != "succeeded":
        raise RuntimeError(f"X video processing failed: {info}")

    r = requests.post(f"{X_API}/tweets", headers=h, timeout=60,
                      json={"text": x_text(item, cfg), "media": {"media_ids": [media_id]}})
    if not r.ok:
        raise RuntimeError(f"X post failed {r.status_code}: {r.text[:300]}")
    return f"https://x.com/i/status/{r.json()['data']['id']}"


# ---------- WoopSocial (X + Instagram, and more later) ----------
# Accounts are connected once in WoopSocial; the clipper only needs WOOPSOCIAL_API_KEY in .env.local
# (create it at https://app.woopsocial.com/api-access) plus the ids in clipping/config.json -> "woopsocial".

WOOP_API = "https://api.woopsocial.com/v1"


def woop_team(platform: str, cfg: dict) -> dict:
    """Which WoopSocial account holds this platform: 'woopsocial' (X, Instagram) or 'woopsocial2' (Facebook, TikTok)."""
    for name, default_key in (("woopsocial", "WOOPSOCIAL_API_KEY"), ("woopsocial2", "WOOPSOCIAL_API_KEY_2")):
        team = cfg.get(name) or {}
        if team.get("accounts", {}).get(platform):
            return {**team, "key_env": team.get("key_env", default_key)}
    raise RuntimeError(f"No WoopSocial account configured for {platform} in clipping/config.json")


def _woop_headers(key_env: str = "WOOPSOCIAL_API_KEY") -> dict:
    key = os.environ.get(key_env)
    if not key:
        raise RuntimeError(f"Add {key_env} to .env.local (https://app.woopsocial.com/api-access)")
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _woop(method: str, path: str, key_env: str = "WOOPSOCIAL_API_KEY", **kw) -> dict:
    for attempt in range(5):  # max 5 requests at once per key -> 429, wait and retry
        r = requests.request(method, f"{WOOP_API}{path}", headers=_woop_headers(key_env), timeout=120, **kw)
        if r.status_code == 429:
            time.sleep(int(r.headers.get("Retry-After", "1")) + attempt)
            continue
        if not r.ok:
            raise RuntimeError(f"WoopSocial {method} {path} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.content else {}
    raise RuntimeError("WoopSocial is busy (429), try again later")


def woop_free_storage(team: dict, older_than_min: int = 60) -> int:
    """Delete this account's uploaded media older than an hour (posts already went out; a clip that still
    needs a platform simply uploads again - its cached media id is checked below)."""
    from datetime import datetime, timedelta, timezone
    k = team["key_env"]
    cut = datetime.now(timezone.utc) - timedelta(minutes=older_than_min)
    media = _woop("GET", f"/media?projectId={team['project_id']}&limit=100", k).get("media", [])
    n = 0
    for m in media:
        if datetime.fromisoformat(m["createdAt"].replace("Z", "+00:00")) < cut:
            try:
                _woop("DELETE", f"/media/{m['id']}", k)
                n += 1
            except Exception:
                pass
    log(f"WoopSocial storage full - deleted {n} old media")
    return n


def woop_media_id(item: dict, team: dict) -> str:
    """Upload the clip once per WoopSocial account; reuse it for every platform in that account."""
    cache = item.setdefault("woop_media", {})
    k = team["key_env"]
    if cache.get(team["project_id"]):
        # storage clean-ups delete old media, so make sure the cached one still exists
        have = {m["id"] for m in _woop("GET", f"/media?projectId={team['project_id']}&limit=100", k).get("media", [])}
        if cache[team["project_id"]] in have:
            return cache[team["project_id"]]
        cache.pop(team["project_id"], None)
    path = CLIPS / item["file"]
    size = path.stat().st_size
    try:
        s = _woop("POST", "/media/upload-sessions", k, json={"projectId": team["project_id"], "fileSizeInBytes": size})
    except RuntimeError as e:
        if "storage limit" not in str(e):
            raise
        woop_free_storage(team)  # free plan = 1 GB: drop media older than 1 hour, then try once more
        s = _woop("POST", "/media/upload-sessions", k, json={"projectId": team["project_id"], "fileSizeInBytes": size})
    with open(path, "rb") as f:
        for part in sorted(s["parts"], key=lambda p: p["partNumber"]):
            chunk = f.read(s["partSizeInBytes"])
            r = requests.put(part["uploadUrl"], data=chunk, timeout=600)
            if not r.ok:
                raise RuntimeError(f"WoopSocial upload part {part['partNumber']} failed: {r.status_code}")
    sid = s["uploadSessionId"]
    st = _woop("POST", f"/media/upload-sessions/{sid}/complete", k)
    deadline = time.time() + 600
    while st.get("status") not in ("READY", "FAILED", "ABORTED") and time.time() < deadline:
        time.sleep(5)
        st = _woop("GET", f"/media/upload-sessions/{sid}", k)
    if st.get("status") != "READY":
        raise RuntimeError(f"WoopSocial media not ready: {st.get('status')} {st.get('failureMessage', '')}")
    cache[team["project_id"]] = st["mediaId"]
    return st["mediaId"]


def instagram_text(item: dict, cfg: dict) -> str:
    disclosure, required, mention = campaign_bits(item, cfg)
    # ig-caption-writer rules: Instagram shows ~125 characters before "more", so line 1 = hook + main search
    # keyword (creator + GTA 6) with the #ad disclosure kept visible at its end; then the story, a keyword line,
    # one CTA built for sends/shares (the 2026 reach signal), credit, and 3-5 sized hashtags.
    hook = item["title"].strip() + (" #ad" if disclosure else "")
    parts = [hook, item.get("caption", ""), search_keywords(item),
             style(cfg, "instagram")["cta"], "Paid partnership" if disclosure else "",
             " ".join(filter(None, [credit(item), mention])), " ".join(platform_tags(cfg, "instagram", required, item))]
    return "\n\n".join(p for p in parts if p)[:2200]


def _woop_post(platform: str, account: dict, text: str, item: dict, cfg: dict) -> str:
    team = woop_team(account["platform"].lower(), cfg)
    k = team["key_env"]
    # If an earlier try already created this post (e.g. the internet dropped while waiting), check that one
    # instead of posting again - otherwise the clip would appear twice.
    sent = item.setdefault("woop_posts", {})
    pkey = account["platform"].lower()
    if sent.get(pkey):
        post = _woop("GET", f"/posts/{sent[pkey]}", k)
        # A post that already FAILED stays failed forever - re-reading it is not a retry. Drop it and send a new one.
        if not any(sap.get("deliveryStatus") == "FAILED" for sap in post.get("socialAccountPosts", [])):
            return _woop_wait(platform, post, k)
        sent.pop(pkey, None)
    media_id = woop_media_id(item, team)
    post = _woop("POST", "/posts", k, json={
        "content": [{"text": text, "media": [{"type": "MEDIA_LIBRARY", "mediaId": media_id}]}],
        "schedule": {"type": "PUBLISH_NOW"},
        "socialAccounts": [account],
    })
    sent[pkey] = post["id"]
    return _woop_wait(platform, post, k)


def _woop_wait(platform: str, post: dict, k: str) -> str:
    deadline = time.time() + 900
    while time.time() < deadline:
        for sap in post.get("socialAccountPosts", []):
            if sap.get("deliveryStatus") == "PUBLISHED":
                return sap.get("externalPostUrl") or f"woopsocial post {post['id']}"
            if sap.get("deliveryStatus") == "FAILED":
                raise RuntimeError(f"{platform} via WoopSocial failed: {sap.get('errorMessage')}")
        time.sleep(10)
        post = _woop("GET", f"/posts/{post['id']}", k)
    raise RuntimeError(f"{platform} via WoopSocial still sending after 15 min (post {post['id']})")


def post_x_woop(item: dict, cfg: dict) -> str:
    acc = woop_team("x", cfg)["accounts"]["x"]
    return _woop_post("X", {"platform": "X", "socialAccountId": acc}, x_text(item, cfg), item, cfg)


def post_instagram_woop(item: dict, cfg: dict) -> str:
    acc = woop_team("instagram", cfg)["accounts"]["instagram"]
    return _woop_post("Instagram", {"platform": "INSTAGRAM", "socialAccountId": acc, "postType": "REEL"},
                      instagram_text(item, cfg), item, cfg)


def facebook_text(item: dict, cfg: dict) -> str:
    disclosure, required, mention = campaign_bits(item, cfg)
    # Facebook search and Reels recommendations read the caption: title, keyword line, a comment question, 3-5 tags
    st = style(cfg, "facebook")
    cta = st.get("cta_facts", st["cta"]) if item.get("series") == "niche" else st["cta"]
    parts = [disclosure, item["title"].strip(), item.get("caption", ""), search_keywords(item),
             cta, " ".join(filter(None, [credit(item), mention])),
             " ".join(platform_tags(cfg, "facebook", required, item))]
    return "\n\n".join(p for p in parts if p)[:2200]


def tiktok_text(item: dict, cfg: dict) -> str:
    disclosure, required, mention = campaign_bits(item, cfg)
    # TikTok search reads the caption: keyword-rich title + short caption, a CTA, then 3-5 tags
    parts = [disclosure, item["title"].strip(), item.get("caption", ""), search_keywords(item),
             style(cfg, "tiktok")["cta"],
             " ".join(filter(None, [credit(item), mention])), " ".join(platform_tags(cfg, "tiktok", required, item))]
    return "\n\n".join(p for p in parts if p)[:2200]


def post_facebook_woop(item: dict, cfg: dict) -> str:
    acc = woop_team("facebook", cfg)["accounts"]["facebook"]
    return _woop_post("Facebook", {"platform": "FACEBOOK", "socialAccountId": acc, "postType": "REEL"},
                      facebook_text(item, cfg), item, cfg)


def post_tiktok_woop(item: dict, cfg: dict) -> str:
    acc = woop_team("tiktok", cfg)["accounts"]["tiktok"]
    is_campaign = bool(item.get("campaign"))
    return _woop_post("TikTok", {
        "platform": "TIKTOK", "socialAccountId": acc, "postType": "VIDEO", "postMode": "DIRECT_POST",
        "privacyLevel": cfg.get("tiktok_privacy", "PUBLIC_TO_EVERYONE"),
        "allowComment": True, "allowDuet": True, "allowStitch": True, "autoAddMusic": False,
        "isBrandedContent": is_campaign, "isYourBrand": False,
    }, tiktok_text(item, cfg), item, cfg)


# ---------- registry ----------

def _via_meta(platform: str, cfg: dict) -> bool:
    """Instagram/Facebook go free through Meta's own API once `autoclip.py meta-setup` was run."""
    import meta
    # The Meta token has no pages_manage_posts yet, so Facebook goes via WoopSocial unless meta_facebook is set.
    if platform == "facebook" and not cfg.get("meta_facebook", False):
        return False
    return cfg.get("meta_direct", True) and meta.connected(platform)


def post_instagram(item: dict, cfg: dict) -> str:
    if _via_meta("instagram", cfg):
        import meta
        return meta.post_instagram(item, cfg, instagram_text(item, cfg))
    return post_instagram_woop(item, cfg)


def post_facebook(item: dict, cfg: dict) -> str:
    if _via_meta("facebook", cfg):
        import meta
        return meta.post_facebook(item, cfg, facebook_text(item, cfg))
    return post_facebook_woop(item, cfg)


def post_x(item: dict, cfg: dict) -> str:
    """X goes through the free official X API once its keys are in .env.local (see xapi.py), else WoopSocial."""
    import xapi
    try:
        return post_x_woop(item, cfg)  # WoopSocial first
    except Exception as e:
        if not xapi.connected():
            raise  # "Insufficient credits" pauses X for the day; the "Jarvis - X share" task sends clips to Telegram
        log(f"  X via WoopSocial failed ({str(e)[:100]}) - trying the X API")
        return xapi.post(item, x_text(item, cfg))


POSTERS = {"youtube": post_youtube, "x": post_x, "instagram": post_instagram,
           "facebook": post_facebook, "tiktok": post_tiktok_woop}
AUTH = {"youtube": auth_youtube, "x": auth_x}
WOOP_PLATFORMS = {"x", "instagram", "facebook", "tiktok"}


def connected(platform: str, cfg: dict | None = None) -> bool:
    if platform in ("instagram", "facebook"):
        from common import config
        if _via_meta(platform, cfg or config()):
            return True
    if platform == "x":
        import xapi
        if xapi.connected():
            return True
    if platform in WOOP_PLATFORMS:
        from common import config
        cfg = cfg or config()
        try:
            team = woop_team(platform, cfg)
        except RuntimeError:
            return False
        return bool(os.environ.get(team["key_env"]))
    return (TOKENS / f"{platform}.json").exists()
