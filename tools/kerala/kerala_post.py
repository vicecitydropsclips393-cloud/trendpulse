"""Kerala to Germany: upload the ready Malayalam Shorts (jj/03-videos) one per day as SCHEDULED YouTube posts.
Each run uploads the next Short that isn't uploaded yet, private with publishAt = the next free daily slot
(15:00 Berlin = 19:30 IST, Kerala evening). YouTube publishes it by itself, laptop on or off.
Also adds the channel's question comment to Shorts that have gone public.
Login: clipping/.tokens/youtube_kerala.json (Kerala to Germany channel only - never the GTA channel).
Usage: python kerala_post.py [run | status | dry]"""
import json, sys, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
VIDEOS = ROOT / "jj" / "03-videos"
TOKEN = ROOT / "clipping" / ".tokens" / "youtube_kerala.json"
STATE = ROOT / "clipping" / "kerala_state.json"
LOG = ROOT / "clipping" / "logs" / "kerala.log"
BERLIN = ZoneInfo("Europe/Berlin")
# Berlin times (IST = +4:30 in winter): 06:30 = 11:00, 08:30 = 13:00, 12:00 = 16:30, 15:00 = 19:30, 17:30 = 22:00 - five Shorts a day
SLOTS = [(6, 30), (8, 30), (12, 0), (15, 0), (17, 30)]
PER_RUN = 1               # one upload per run keeps the shared YouTube API quota safe (1,600 units each)
CHANNEL = "Kerala to Germany"
COMMENT = "Germany-yil eathu route aanu ningalkku interest? 1) Nursing 2) Ausbildung 3) Studies 4) Opportunity Card 👇"
BASE_TAGS = ["germany malayalam", "kerala to germany", "malayali in germany", "germany malayalam shorts"]
FOOT = "\n\nOfficial info: make-it-in-germany.com\n#GermanyMalayalam #KeralaToGermany"

# Order = posting order. 01/02/03 are already on the channel.
SHORTS = [
 {"file": "short-04-german-words.mp4",
  "title": "5 German Words Malayalathil 🇩🇪 Learn German in Malayalam Day 1 #shorts",
  "desc": "Germany-yil survive cheyyan ee 5 words mathi! Hallo, Danke, Bitte, Entschuldigung, Tschüss. Daily oru German word-nu follow cheyyu!\nLearn German in Malayalam | German language Malayalam | German A1 Malayalam\n#LearnGerman #GermanMalayalam #GermanLanguage #Deutsch",
  "tags": ["learn german in malayalam", "german language malayalam", "german a1 malayalam", "basic german words", "german for beginners", "deutsch lernen"]},
 {"file": "short-05-opportunity-card.mp4",
  "title": "Job Offer Illathe Germany? ✈️ Opportunity Card Malayalam | Chancenkarte #shorts",
  "desc": "Job offer illathe Germany-yil povan pattum! Opportunity Card (Chancenkarte) — points system: padippu, experience, language, age. Germany-yil poyi joli thedam, part-time joli-um cheyyam. Full process next video-il!\n#OpportunityCard #Chancenkarte #GermanyVisa #GermanyJobSeeker",
  "tags": ["opportunity card germany malayalam", "chancenkarte malayalam", "germany job seeker visa", "germany opportunity card points", "germany without job offer", "germany work visa 2026"]},
 {"file": "short-06-goethe-vs-telc.mp4",
  "title": "Goethe vs telc 🤔 Eathu German Exam Ezhuthanam? | German Exam Malayalam #shorts",
  "desc": "German language exam: Goethe aano telc aano? Randum Germany accept cheyyunna certificates aanu. Exam date, centre dooram, fees nokki select cheyyu — pakshe ningalude employer / university eathu chodikkunnu ennu aadyam check cheyyu!\n#GoetheExam #telc #GermanExam #GermanB1",
  "tags": ["goethe vs telc", "goethe exam malayalam", "telc exam malayalam", "german b1 exam", "german language exam kerala", "goethe a1 b1 b2"]},
 {"file": "short-07-german-numbers.mp4",
  "title": "German Numbers 1-5 Malayalathil 🔢 Learn German in Malayalam Day 2 #shorts",
  "desc": "German-il onnu muthal anchu vare: Eins, Zwei, Drei, Vier, Fünf! Daily German lesson Malayalathil — follow cheyyu.\n#LearnGerman #GermanMalayalam #GermanNumbers #Deutsch",
  "tags": ["german numbers malayalam", "learn german in malayalam", "german counting", "german a1 malayalam", "eins zwei drei", "deutsch lernen"]},
 {"file": "short-08-documents.mp4",
  "title": "Germany Pokunnathinu Munpu Ee 3 Documents Ready Aakku! 📄 Germany Malayalam #shorts",
  "desc": "Germany plan undo? Ippol thanne ready aakku: 1) Passport (expiry date check cheyyu!) 2) Padippinte certificates 3) German / English language certificate. Germany plan ulla friend-nu share cheyyu!\n#GermanyVisa #GermanyDocuments #StudyInGermany #GermanyJobs",
  "tags": ["germany documents malayalam", "germany visa documents", "documents for germany", "germany visa malayalam", "passport validity germany", "germany plan kerala"]},
 {"file": "short-09-weather.mp4",
  "title": "Kerala Choodu vs Germany Thanuppu 🥶 Winter Life Malayalam #shorts",
  "desc": "Keralathile choodil ninnu Germany-ile thanuppilekku! Winter-il nalla thanuppu, chilayidathu snow, vaikunneram nerathe iruttum. Kondu pokanam: nalla jacket, thermals, gloves. Ningalkku thanuppu ishtamaano? Comment cheyyu!\n#GermanyWinter #GermanyLife #MalayaliInGermany #KeralaVsGermany",
  "tags": ["germany winter malayalam", "germany weather", "germany life malayalam", "kerala vs germany", "winter clothes germany", "snow germany"]},
 {"file": "short-10-study-free.mp4",
  "title": "Germany-yil FREE Padippu? 🎓 Sathyam, Pakshe... | Study in Germany Malayalam #shorts",
  "desc": "Germany-yil free aayi padikkam — sathyam, pakshe! Mikka public university-kalilum tuition fees illa. Pakshe cheriya semester fee, living cost, blocked account — ithokke venam. Full details adutha video-il!\n#StudyInGermany #FreeEducation #BlockedAccount #GermanyStudents",
  "tags": ["study in germany malayalam", "free education germany", "germany public university", "blocked account germany", "semester fee germany", "study abroad malayalam"]},
]


def log(msg: str) -> None:
    line = f"[{dt.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {"uploaded": {}}


def save_state(s: dict) -> None:
    STATE.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")


def youtube():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    c = Credentials.from_authorized_user_file(str(TOKEN))
    if not c.valid:
        c.refresh(Request())
        TOKEN.write_text(c.to_json(), encoding="utf-8")
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    title = yt.channels().list(part="snippet", mine=True).execute()["items"][0]["snippet"]["title"]
    if title != CHANNEL:  # safety: never upload Kerala videos to another channel
        raise SystemExit(f"Login is for '{title}', not '{CHANNEL}' - stopping.")
    return yt


def next_slot(state: dict) -> dt.datetime:
    """Earliest free slot (08:30 or 15:00 Berlin) at least 45 min from now, not within an hour of a taken one."""
    now = dt.datetime.now(BERLIN)
    taken = [dt.datetime.fromisoformat(v["publish_at"]) for v in state["uploaded"].values()]
    day = now.date()
    while True:
        for h, m in SLOTS:
            cand = dt.datetime.combine(day, dt.time(h, m), BERLIN)
            if cand > now + dt.timedelta(minutes=45) and all(abs((cand - t).total_seconds()) > 3600 for t in taken):
                return cand
        day += dt.timedelta(days=1)


def on_channel(yt, title: str) -> str | None:
    """Video id if the channel's latest 25 uploads already have this title (two overlapping runs uploaded a Short twice)."""
    up = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    items = yt.playlistItems().list(part="snippet", playlistId=up, maxResults=25).execute().get("items", [])
    for it in items:
        if it["snippet"]["title"].strip() == title[:100].strip():
            return it["snippet"]["resourceId"]["videoId"]
    return None


def add_comments(yt, state: dict) -> None:
    now = dt.datetime.now(dt.timezone.utc)
    for f, v in state["uploaded"].items():
        if v.get("commented") or dt.datetime.fromisoformat(v["publish_at"]) > now:
            continue
        try:
            yt.commentThreads().insert(part="snippet", body={"snippet": {"videoId": v["id"],
                "topLevelComment": {"snippet": {"textOriginal": COMMENT}}}}).execute()
            v["commented"] = True
            log(f"comment added on {f} ({v['id']})")
        except Exception as e:
            log(f"comment on {f} failed: {str(e)[:150]}")


def run(dry: bool = False) -> None:
    state = load_state()
    todo = [s for s in SHORTS if s["file"] not in state["uploaded"]]
    if not todo:
        log("all ready Shorts are uploaded/scheduled - make new ones in jj/03-videos and add them to SHORTS")
        return
    if dry:
        for s in todo:
            log(f"DRY next: {s['file']} -> {next_slot(state):%Y-%m-%d %H:%M %Z} | {s['title']}")
            state["uploaded"][s["file"]] = {"publish_at": next_slot(state).isoformat(), "id": "dry"}
        return
    from googleapiclient.http import MediaFileUpload
    yt = youtube()
    add_comments(yt, state)
    save_state(state)
    for s in todo[:PER_RUN]:
        when = next_slot(state)
        body = {
            "snippet": {"title": s["title"][:100], "description": s["desc"] + FOOT,
                        "tags": s["tags"] + BASE_TAGS, "categoryId": "27",
                        "defaultLanguage": "ml", "defaultAudioLanguage": "ml"},
            "status": {"privacyStatus": "private", "publishAt": when.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
                       "selfDeclaredMadeForKids": False},
        }
        dup = on_channel(yt, s["title"])
        if dup:  # already uploaded by an overlapping run: record it instead of uploading again
            log(f"{s['file']} is already on the channel ({dup}) - not uploading twice")
            state["uploaded"][s["file"]] = {"id": dup, "publish_at": when.isoformat(), "title": s["title"]}
            save_state(state)
            continue
        media = MediaFileUpload(str(VIDEOS / s["file"]), mimetype="video/mp4", resumable=True)
        try:
            res = yt.videos().insert(part="snippet,status", body=body, media_body=media).execute()
        except Exception as e:
            log(f"upload of {s['file']} FAILED: {str(e)[:200]}")
            return
        state["uploaded"][s["file"]] = {"id": res["id"], "publish_at": when.isoformat(), "title": s["title"]}
        save_state(state)
        log(f"scheduled {s['file']} -> https://youtube.com/shorts/{res['id']} goes public {when:%a %d %b %H:%M} Berlin")


def status() -> None:
    state = load_state()
    for s in SHORTS:
        v = state["uploaded"].get(s["file"])
        print(("✓ " + v["publish_at"][:16] + "  https://youtube.com/shorts/" + v["id"]) if v else "· waiting", "|", s["file"])


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    {"run": lambda: run(), "dry": lambda: run(dry=True), "status": status}[cmd]()
