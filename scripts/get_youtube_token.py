"""Run ONCE on your own PC to authorise the agent to upload to your channel.

  pip install google-auth-oauthlib
  python scripts/get_youtube_token.py

Needs client_secret.json (your Google Cloud OAuth "Desktop app" client) in the same folder you run it from.
A browser opens: sign in with the account that owns the channel and allow access.
It writes token.json. Copy ALL of its contents into a GitHub secret named YT_TOKEN_JSON.
Keep token.json private: it gives upload access to your channel. Never commit it.
"""
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl"]

flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
Path("token.json").write_text(creds.to_json(), encoding="utf-8")
print("Saved token.json. Copy its full contents into the GitHub secret YT_TOKEN_JSON.")
