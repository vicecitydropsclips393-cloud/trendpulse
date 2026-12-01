"""Shared paths, settings, queue and logging for the Jarvis auto-clipper."""

import json
import os
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # the jarvis folder
DATA = ROOT / "clipping"                            # everything the clipper makes lives here
INBOX = DATA / "inbox"                              # inbox/<creator>/permission.txt + long videos
IMPORT = DATA / "import"                            # import/<creator>/permission.txt + clips exported from Clips Kitty
WORK = DATA / "work"                                # transcripts per video
CLIPS = DATA / "clips"                              # finished vertical clips
TOKENS = DATA / ".tokens"                           # platform logins (never share this folder)
LOGS = DATA / "logs"
QUEUE = DATA / "queue.json"
CONFIG = DATA / "config.json"

PLATFORMS = ["youtube", "x", "instagram", "facebook", "tiktok"]

DEFAULT_CONFIG = {
    "platforms": {p: True for p in PLATFORMS},       # turn a platform off with false
    "niche": "GTA 6",                                # what the channel is about (guides clip picking + hashtags)
    "hashtags": ["#GTA6", "#GTAVI", "#Gaming", "#Shorts"],
    # Cross-promotion: fill in your handles; every post points viewers to your other accounts.
    "profiles": {"youtube": "", "x": ""},             # e.g. "@ViceCityDrops"
    # Paid campaigns (Content Rewards etc.): disclosure shown at the start of the clip and the caption
    "disclosure": "#ad Paid partnership",
    "disclosure_on_screen": True,
    "submit_minutes": 30,                            # campaigns pay only if you submit within this time
    "posts_per_day": 5,
    "post_times": ["09:00", "12:00", "15:00", "18:00", "21:00"],
    "make_time": "07:00",                            # new clips are ready for review by this time
    "clips_per_video": 8,
    "min_seconds": 20,
    "max_seconds": 60,
    "layout": "crop",                                # "crop" = fill 9:16, "blur" = full frame on blurred background
    "whisper_model": "small",                        # "medium" is more accurate but slower
}

EXAMPLE_PERMISSION = """# Put this file in every creator folder inside clipping/inbox/.
# Videos are only clipped when 'creator' and 'proof' are filled in.
creator: Creator Name
handle: @their_handle
proof: Where and when they gave you permission (e.g. "email from them on 2026-11-01")
# Optional: layout: blur   (use for wide shots with several people)

# Optional - paid campaign (e.g. Content Rewards). Fill these in to get paid for the views:
# campaign: https://contentrewards.com/c/campaigns/...
# hashtags: #DylanPage          (required tags, they go first in every caption)
# mention: @dylanpage           (tag the creator if the brief asks)
# platforms: youtube, x         (only post where the campaign pays)
"""


def ensure_dirs() -> None:
    for d in (INBOX, IMPORT, WORK, CLIPS, TOKENS, LOGS):
        d.mkdir(parents=True, exist_ok=True)
    for base in (INBOX, IMPORT):
        example = base / "_EXAMPLE_creator"
        if not example.exists():
            example.mkdir()
            (example / "permission.txt").write_text(EXAMPLE_PERMISSION, encoding="utf-8")


def load_env() -> None:
    """Read keys from .env.local (never hard-code keys)."""
    env = ROOT / ".env.local"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def config() -> dict:
    ensure_dirs()
    if not CONFIG.exists():
        CONFIG.write_text(json.dumps(DEFAULT_CONFIG, indent=2), encoding="utf-8")
    cfg = {**DEFAULT_CONFIG, **json.loads(CONFIG.read_text(encoding="utf-8"))}
    cfg["platforms"] = {**DEFAULT_CONFIG["platforms"], **cfg.get("platforms", {})}
    return cfg


def load_queue() -> dict:
    if QUEUE.exists():
        q = json.loads(QUEUE.read_text(encoding="utf-8"))
    else:
        q = {}
    q.setdefault("processed", {})
    q.setdefault("clips", [])
    return q


def save_queue(q: dict) -> None:
    tmp = QUEUE.with_suffix(".tmp")
    tmp.write_text(json.dumps(q, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, QUEUE)


def read_token(name: str) -> dict | None:
    f = TOKENS / f"{name}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def write_token(name: str, data: dict) -> None:
    TOKENS.mkdir(parents=True, exist_ok=True)
    (TOKENS / f"{name}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")


def now() -> float:
    return time.time()


def notify(title: str, body: str) -> None:
    """Windows pop-up notification (best effort - never stops posting if it fails)."""
    import subprocess

    def q(s: str) -> str:
        return s.replace("'", "''").replace("&", "and").replace("<", "").replace(">", "")

    ps = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] | Out-Null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime] | Out-Null;"
        "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
        f"$x.LoadXml('<toast scenario=\"reminder\"><visual><binding template=\"ToastGeneric\"><text>{q(title)}</text>"
        f"<text>{q(body)}</text></binding></visual></toast>');"
        "$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show("
        "[Windows.UI.Notifications.ToastNotification]::new($x))"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], timeout=30, capture_output=True)
    except Exception:
        pass


def telegram(text: str) -> bool:
    """Message Manav on Telegram via the Jarvis bot (best effort - never stops posting if it fails)."""
    try:
        import requests
        load_env()
        tok = os.environ.get("TELEGRAM_BOT_TOKEN")
        chat = os.environ.get("TELEGRAM_ADMIN_CHAT", "")
        if not tok:
            return False
        r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True}, timeout=30)
        return r.ok
    except Exception:
        return False


def log(msg: str) -> None:
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line, flush=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    with open(LOGS / "autoclip.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")
