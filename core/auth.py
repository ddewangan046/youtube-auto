"""YouTube OAuth — ek baar login, token refresh ke saath save.

Setup (ek baar):
  1. https://console.cloud.google.com  ->  naya project
  2. "YouTube Data API v3" enable karo
  3. OAuth consent screen -> External -> apne aap ko test user add karo
  4. Credentials -> Create credentials -> OAuth client ID -> Desktop app
  5. JSON download karke project root me `client_secret.json` rakho
  6. python run.py --auth usa
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
]
TOKENS = ROOT / "tokens"


def _imports():
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as e:
        raise SystemExit(
            "Google libraries nahi mile. Chalao:\n"
            "  pip install google-api-python-client google-auth-oauthlib google-auth-httplib2\n"
            f"({e})"
        )
    return Request, Credentials, InstalledAppFlow, build


def _paths(cfg):
    secret = cfg.get("client_secret") or str(ROOT / "client_secret.json")
    if not os.path.isabs(secret):
        secret = str(ROOT / secret)
    token = str(TOKENS / f"{cfg['channel']}.json")
    return secret, token


def _save(creds, token_path):
    os.makedirs(os.path.dirname(token_path), exist_ok=True)
    with open(token_path, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    os.chmod(token_path, 0o600)


def get_service(cfg, interactive=True):
    Request, Credentials, InstalledAppFlow, build = _imports()
    secret, token_path = _paths(cfg)

    creds = None
    if os.path.exists(token_path):
        try:
            creds = Credentials.from_authorized_user_file(token_path, SCOPES)
        except Exception:
            creds = None

    if creds and creds.valid:
        return build("youtube", "v3", credentials=creds, cache_discovery=False)

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            _save(creds, token_path)
            return build("youtube", "v3", credentials=creds, cache_discovery=False)
        except Exception:
            creds = None

    if not interactive:
        raise SystemExit(
            f"Login nahi hai ({cfg['channel']}). Chalao: python run.py --auth {cfg['channel']}"
        )

    if not os.path.exists(secret):
        raise SystemExit(
            f"client_secret.json nahi mila: {secret}\n"
            "Google Cloud Console se OAuth Desktop client JSON download karke wahan rakho."
        )

    flow = InstalledAppFlow.from_client_secrets_file(secret, SCOPES)
    creds = flow.run_local_server(
        port=8080,
        open_browser=True,
        authorization_prompt_message="Browser me ye link kholo:\n{url}\n",
        success_message="Login ho gaya. Is tab ko band kar sakte ho.",
    )
    _save(creds, token_path)
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def status(cfg):
    secret, token_path = _paths(cfg)
    return {
        "client_secret": os.path.exists(secret),
        "token": os.path.exists(token_path),
        "token_path": token_path,
    }
