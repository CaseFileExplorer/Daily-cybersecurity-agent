# Daily YouTube agent (free version: Claude app + Python + GitHub Actions)

You write a week of scripts with Claude in the Claude app (the free plan works). Every day, this project
takes the next script, turns it into an animated explainer video and uploads it, with no one at the keyboard.

```
Once a week (you, ~15 min)
   └─ Claude app + PROMPT.md  → 7 script files → queue/

Every day (GitHub Actions, in the cloud, free)
   ├─ 1. Take the next script from queue/ and check it
   ├─ 2. Piper (free, offline) reads the narration aloud  → voice.wav + word timings
   ├─ 3. Captions are timed to the words                  → captions.srt
   ├─ 4. The animation is drawn and encoded with FFmpeg   → video.mp4 + thumbnail.png
   ├─ 5. Upload to YouTube: video, captions, thumbnail    → https://youtu.be/…
   └─ 6. The used script moves to state/published/
```

Look and feel: the same paper / ink / red style as the Mirai video, with red wipe transitions, zoom-ins on
hook words and word-by-word captions.

---

## What it costs: nothing

| Item | Cost |
|---|---|
| Scripts | Written by you with Claude in the Claude app; the free plan works |
| Piper voice, FFmpeg, fonts, this code | Free and open source |
| GitHub Actions | Free for public repositories; private repositories get a monthly allowance of free minutes, and one run takes about 5–10 minutes |
| YouTube API | Free (one upload a day is far below the daily quota) |

---

## Setup (about 15 minutes, once)

You already did the Google Cloud part for the Mirai upload, so some steps are quick.

### 1. Put the project on GitHub

1. Create a new repository on github.com (a **private** one is fine). Do not add a README.
2. Unzip this project on your PC, then in PowerShell, inside the project folder, run these **one line at a time**:
   ```powershell
   git init
   git add .
   git commit -m "Daily YouTube agent"
   git branch -M main
   git remote add origin https://github.com/YOUR-NAME/YOUR-REPO.git
   git push -u origin main
   ```
   (Or use GitHub Desktop: *Add existing repository*, then *Publish*.)

The `.gitignore` already keeps `client_secret.json` and `token.json` out of GitHub. Never commit them.

### 2. Add your YouTube token as a secret

You can **reuse the `token_upload.json`** that `upload_mirai.py` created on your Desktop: it already has
upload and caption permissions. Open it in Notepad and copy everything.
(Or create a fresh one: put `client_secret.json` in the project folder and run
`python scripts/get_youtube_token.py`, then copy the contents of the new `token.json`.)

In your repository: **Settings → Secrets and variables → Actions → New repository secret**
- Name: `YT_TOKEN_JSON`
- Value: the whole content of the token file

> Your Google Cloud OAuth app must be **published ("In production")**, which you already did. An app left in
> "Testing" gives tokens that stop working after 7 days, and the daily run would start failing.

### 3. Fill the queue

The queue already holds one sample script (`queue/001-mirai-botnet.json`). Write more with
**PROMPT.md** (copy the prompt into the Claude app, then save each script in `queue/`).

### 4. Test run (no upload)

1. **Actions** tab → **Daily video** → **Run workflow** → tick **dry_run** → **Run workflow**.
2. Wait 5–10 minutes. Open the finished run → **Artifacts** → download `video-…` → watch `video.mp4`
   and check `thumbnail.png`. A dry run leaves the script in the queue.

### 5. First real run

Run the workflow again **without** dry_run. The log ends with the video link.
From now on it runs by itself every day at **09:17 UTC**. To change the time, edit the `cron` line in
`.github/workflows/daily-video.yml` (times are UTC).

GitHub emails you when a run fails, including when the queue is empty: that is your reminder to add scripts.

---

## Going public automatically (read this)

`config.json` is set to `"privacy": "public"`. But YouTube has a rule for apps like this one: videos uploaded
through the API by a Google Cloud project that has **not passed YouTube's API compliance audit** are locked to
**private**, whatever the script asks for. The agent detects this and prints a warning in the log.

Until your project passes the audit:
- the daily video still uploads, but as private;
- make it public yourself in YouTube Studio (one click), or keep it as a daily review step.

To remove the lock, apply for the audit with the **YouTube API Services audit and quota extension form**
(linked from the YouTube Data API documentation). Describe the project honestly: a personal tool that uploads
your own videos to your own channel.

---

## Make it yours: `config.json`

| Setting | What it does |
|---|---|
| `channel.language` | Language of the captions (also change the Piper voice and write scripts in that language). |
| `video.target_seconds` | The length you aim for; the script check warns when a script is much shorter or longer. |
| `voice.piper_voice` | The Piper voice. Also update `PIPER_VOICE` at the top of the workflow file. |
| `voice.length_scale` | Speaking speed: 1.0 normal, 1.1 slower, 0.9 faster. |
| `youtube.privacy` | `public`, `unlisted` or `private`. |

Piper voices to try (all free): `en_US-lessac-medium` (default), `en_US-ryan-high`, `en_GB-alan-medium`,
`fr_FR-siwis-medium` (French). Listen to samples on the Piper voices page before switching.

---

## Run it on your PC (optional, for testing)

```powershell
pip install -r requirements.txt
python -m piper.download_voices en_US-lessac-medium --download-dir voices
python agent/main.py --dry-run
```
You also need FFmpeg on your PATH and the fonts in `assets/fonts` installed (double-click each, then
*Install*). For a real upload from your PC, set the token first:
`$env:YT_TOKEN_JSON = Get-Content token.json -Raw`, then `python agent/main.py`.

---

## Where each part of the presentation lives

| Presentation | Here |
|---|---|
| Steps 1–4: the agent writes the script (persona, rules, structured output) | `PROMPT.md` in the Claude app, checked by `agent/episode_check.py` |
| Step 5: voice and captions | `agent/voice.py`, `agent/words_to_captions.py` |
| Step 6: automatic editing | `agent/render.py` (cairo + FFmpeg) |
| Step 7: YouTube upload | `agent/upload.py` |
| Step 8: daily schedule | `.github/workflows/daily-video.yml` |

To go fully hands-off later, the writing step can be moved back into the code with the Claude Agent SDK
(paid API usage).

---

## Your responsibilities

- **Read each script before it goes in the queue.** Videos publish automatically, so a mistake goes live too.
- **YouTube's rules.** Mass-produced, repetitive videos can lose monetisation. Keep topics varied and useful.
  The description already says the narration is a synthetic voice.
- **Facts and people.** No personal data, no leaked content, no accusations that are not established.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `The queue is empty` | Add scripts to `queue/` (PROMPT.md). |
| `… is not valid JSON` or `… has problems` | The log names the file and what is wrong. Fix it on GitHub (pencil icon) or delete it. The queue waits until then. |
| `YT_TOKEN_JSON is not set` | Add the secret (step 2). The name must match exactly. |
| `invalid_grant` during upload | The token expired or was revoked: create a new one and update the secret. Check the OAuth app is published. |
| Video uploaded but private | The audit lock: see *Going public automatically*. |
| `thumbnail not set` | Verify your channel by phone at youtube.com/verify, then custom thumbnails work. |
| Voice download fails | Re-run the workflow; check the voice name in both `config.json` and the workflow file. |
