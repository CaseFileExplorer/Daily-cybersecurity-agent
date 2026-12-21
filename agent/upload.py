"""Step 5: upload to YouTube (video, captions, thumbnail) using a saved OAuth token.

The token comes from the YT_TOKEN_JSON environment variable (a GitHub secret holding the
contents of token.json created once on your PC by scripts/get_youtube_token.py).
"""
import json
import os

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl"]


def youtube_client():
    raw = os.environ.get("YT_TOKEN_JSON")
    if not raw:
        raise RuntimeError("YT_TOKEN_JSON is not set. Create it with scripts/get_youtube_token.py and add it as a GitHub secret.")
    creds = Credentials.from_authorized_user_info(json.loads(raw), SCOPES)
    if not creds.valid:
        creds.refresh(Request())
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def full_description(episode):
    lines = [episode["description"].strip(), ""]
    if episode.get("sources"):
        lines.append("Sources:")
        lines += [f"- {s['title']}: {s['url']}" for s in episode["sources"]]
    lines += ["", "Narration: synthetic voice. Script researched and written with AI, checked against the sources above."]
    return "\n".join(lines)[:5000]


def upload(episode, video_path, srt_path, thumb_path, cfg):
    yc = cfg["youtube"]
    yt = youtube_client()
    body = {
        "snippet": {"title": episode["title"][:100], "description": full_description(episode),
                    "tags": episode.get("tags", [])[:30], "categoryId": yc.get("category_id", "28"),
                    "defaultLanguage": cfg["channel"]["language"], "defaultAudioLanguage": cfg["channel"]["language"]},
        "status": {"privacyStatus": yc.get("privacy", "public"), "selfDeclaredMadeForKids": yc.get("made_for_kids", False)},
    }
    media = MediaFileUpload(str(video_path), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"  upload {int(status.progress() * 100)}%")
    vid = resp["id"]
    print(f"  uploaded: https://youtu.be/{vid}")

    if yc.get("upload_captions", True) and srt_path:
        try:
            yt.captions().insert(part="snippet",
                                 body={"snippet": {"videoId": vid, "language": cfg["channel"]["language"], "name": "Captions", "isDraft": False}},
                                 media_body=MediaFileUpload(str(srt_path), mimetype="application/octet-stream")).execute()
            print("  captions added")
        except Exception as e:  # captions are a bonus; never fail the run for them
            print(f"  WARNING: captions not added: {e}")

    if yc.get("set_thumbnail", True) and thumb_path:
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumb_path), mimetype="image/png")).execute()
            print("  thumbnail set")
        except Exception as e:  # needs a phone-verified channel
            print(f"  WARNING: thumbnail not set (is your channel phone-verified?): {e}")

    try:
        st = yt.videos().list(part="status", id=vid).execute()["items"][0]["status"]
        if yc.get("privacy") == "public" and st.get("privacyStatus") != "public":
            print("  WARNING: YouTube kept this video PRIVATE. Uploads from an API project that has not passed "
                  "YouTube's compliance audit are locked to private. See README, section 'Going public automatically'.")
    except Exception:
        pass
    return vid
