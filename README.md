# TrendPulse (cloud)

Public repo (secrets live only in GitHub Secrets). GitHub Actions runs `tools/trends/trends.py cycle` 5x a day so TrendPulse posts with the laptop off.
State (`clipping/trends/state.json`) and settings (`config.json`) live here; the Telegram bot @TrendPulseNowBot
(webhook on the Jarvis Vercel site) switches it on/off and starts runs.

Code is copied from the Jarvis folder with `tools/trends/sync_cloud.py` - edit it there, then sync.
Secrets (GitHub → Settings → Secrets → Actions): `ENV_LOCAL` (the needed .env lines), `YOUTUBE_TRENDS_TOKEN`.
