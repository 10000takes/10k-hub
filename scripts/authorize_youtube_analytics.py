#!/usr/bin/env python3
"""One-time local OAuth setup for the read-only YouTube Analytics collector.

Usage: python3 scripts/authorize_youtube_analytics.py /path/to/desktop-client.json
The client JSON and resulting refresh token stay outside this repository.
"""
import base64
import hashlib
import json
import os
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
OUTPUT = Path.home() / ".config" / "10k-hub" / "youtube-analytics-refresh-token"


def authorize(client_file):
    client_file = Path(client_file).expanduser().resolve()
    repo = Path(__file__).resolve().parent.parent
    if client_file == repo or repo in client_file.parents:
        raise RuntimeError("Keep the OAuth client JSON outside the repository")
    if OUTPUT.exists():
        raise RuntimeError("A refresh token file already exists; move it before creating a new grant")
    installed = json.loads(client_file.read_text(encoding="utf-8")).get("installed", {})
    client_id, client_secret = installed.get("client_id"), installed.get("client_secret")
    if not client_id or not client_secret:
        raise RuntimeError("Expected a Google OAuth Desktop app client JSON")
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(32)
    result = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(parsed.query)
            if parsed.path != "/oauth2callback" or params.get("state") != [state]:
                self.send_error(400, "Invalid OAuth callback")
                return
            result["code"] = params.get("code", [None])[0]
            result["error"] = params.get("error", [None])[0]
            body = b"You can close this tab and return to Terminal."
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass  # OAuth codes must not appear in local web server logs.

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.timeout = 180
    redirect = "http://127.0.0.1:{}/oauth2callback".format(server.server_port)
    params = {"client_id": client_id, "redirect_uri": redirect,
              "response_type": "code", "scope": SCOPE, "access_type": "offline",
              "prompt": "consent", "state": state,
              "code_challenge": challenge, "code_challenge_method": "S256"}
    auth_url = AUTH_URL + "?" + urllib.parse.urlencode(params)
    print("Opening Google authorization in your browser. Sign in to the account that owns @10K_Takes.")
    if not webbrowser.open(auth_url):
        print("Open this URL in your browser:\n" + auth_url)
    try:
        server.handle_request()
    finally:
        server.server_close()
    if result.get("error"):
        raise RuntimeError("Google authorization was declined or failed: " + result["error"])
    code = result.get("code")
    if not code:
        raise RuntimeError("No OAuth callback received within three minutes")
    body = urllib.parse.urlencode({"code": code, "client_id": client_id,
                                   "client_secret": client_secret,
                                   "redirect_uri": redirect, "grant_type": "authorization_code",
                                   "code_verifier": verifier}).encode()
    req = urllib.request.Request(TOKEN_URL, data=body,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError("Google token exchange returned HTTP {}".format(exc.code)) from None
    refresh_token = payload.get("refresh_token")
    if not refresh_token:
        raise RuntimeError("Google did not issue a refresh token; check OAuth consent and account access")
    granted = set(payload.get("scope", "").split())
    if granted and SCOPE not in granted:
        raise RuntimeError("The read-only YouTube Analytics scope was not granted")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(OUTPUT, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as target:
        target.write(refresh_token + "\n")
    print("Saved refresh token privately at {}. Add it to the GitHub Actions secret YT_ANALYTICS_REFRESH_TOKEN.".format(OUTPUT))
    print("Also add the Desktop client ID and secret as YT_ANALYTICS_CLIENT_ID and YT_ANALYTICS_CLIENT_SECRET.")


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise RuntimeError("Usage: python3 scripts/authorize_youtube_analytics.py /path/to/desktop-client.json")
        authorize(sys.argv[1])
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(str(error))
