#!/usr/bin/env python3
"""One-time, local X OAuth 2.0 authorization for read-only analytics.

Register http://127.0.0.1:8765/oauth2callback as the Native app callback.
Run: python3 scripts/authorize_x_analytics.py YOUR_X_CLIENT_ID
The refresh token is saved outside this repository and is never printed.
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


CALLBACK = "http://127.0.0.1:8765/oauth2callback"
SCOPES = "tweet.read users.read offline.access"
AUTHORIZE_URL = "https://x.com/i/oauth2/authorize"
TOKEN_URL = "https://api.x.com/2/oauth2/token"
OUTPUT = Path.home() / ".config" / "10k-hub" / "x-analytics-refresh-token"


def authorize(client_id):
    if not client_id or any(c.isspace() for c in client_id):
        raise RuntimeError("Provide the X OAuth 2.0 Client ID from Keys and Tokens")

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
            body = b"X authorization received. Return to Terminal."
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass  # The callback URL contains an authorization code.

    try:
        server = HTTPServer(("127.0.0.1", 8765), Handler)
    except OSError as exc:
        raise RuntimeError("Cannot listen on port 8765; close the app using it and try again") from exc
    server.timeout = 180
    url = AUTHORIZE_URL + "?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": client_id,
        "redirect_uri": CALLBACK, "scope": SCOPES,
        "state": state, "code_challenge": challenge,
        "code_challenge_method": "S256"})
    print("Opening X authorization. Sign in as @10K_Takes and review the read-only permissions.")
    if not webbrowser.open(url):
        print("Open this authorization URL in your browser:\n" + url)
    try:
        server.handle_request()
    finally:
        server.server_close()
    if result.get("error"):
        raise RuntimeError("X authorization failed: " + result["error"])
    if not result.get("code"):
        raise RuntimeError("No X callback arrived within three minutes")

    body = urllib.parse.urlencode({
        "grant_type": "authorization_code", "code": result["code"],
        "client_id": client_id, "redirect_uri": CALLBACK,
        "code_verifier": verifier}).encode()
    req = urllib.request.Request(TOKEN_URL, data=body,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            token = json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError("X token exchange returned HTTP {}".format(exc.code)) from None
    refresh_token = token.get("refresh_token")
    if not refresh_token:
        raise RuntimeError("X did not issue a refresh token; check the offline.access grant")
    granted = set(token.get("scope", "").split())
    if granted and not set(SCOPES.split()).issubset(granted):
        raise RuntimeError("X did not grant all three requested scopes")

    me = urllib.request.Request("https://api.x.com/2/users/me",
                                headers={"Authorization": "Bearer " + token["access_token"]})
    try:
        with urllib.request.urlopen(me, timeout=30) as response:
            username = (json.load(response).get("data") or {}).get("username", "")
    except urllib.error.HTTPError as exc:
        raise RuntimeError("Could not verify the authorized X account (HTTP {})".format(exc.code)) from None
    if username.lower() != "10k_takes":
        raise RuntimeError("Authorized @{}; sign in as @10K_Takes instead".format(username or "unknown"))

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    candidate = OUTPUT.with_name(OUTPUT.name + ".new")
    backup = OUTPUT.with_name(OUTPUT.name + ".previous")
    if OUTPUT.exists() and backup.exists():
        raise RuntimeError("A previous X token backup already exists; move it before reauthorizing again")
    fd = os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as target:
            target.write(refresh_token + "\n")
        if OUTPUT.exists():
            os.replace(OUTPUT, backup)
        try:
            os.replace(candidate, OUTPUT)
        except OSError:
            if backup.exists():
                os.replace(backup, OUTPUT)
            raise
    finally:
        if candidate.exists():
            candidate.unlink()
    print("Verified @10K_Takes. Saved the refresh token privately at {}.".format(OUTPUT))
    if backup.exists():
        print("The previous app's token was kept privately at {}.".format(backup))
    print("Keep this file and its contents out of Git and chat.")


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise RuntimeError("Usage: python3 scripts/authorize_x_analytics.py YOUR_X_CLIENT_ID")
        authorize(sys.argv[1])
    except (KeyError, OSError, ValueError, RuntimeError) as error:
        sys.exit(str(error))
