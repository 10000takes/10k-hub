#!/usr/bin/env python3
"""
Threads token helper. Run on YOUR computer, not in GitHub.

  python3 threads_setup.py exchange
      Swaps the 1-hour token from the Threads token generator for a 60-day
      token. Prompts for the short-lived token and Threads app secret without
      displaying them. THREADS_APP_SECRET may also be set in the environment.

  python3 threads_setup.py refresh
      Extends a still-valid 60-day token for another 60 days. The token must
      be at least 24 hours old. Do this about every 50 days. Prompts for the
      token without displaying it.

  python3 threads_setup.py verify
      Read-only check that the token works and belongs to the expected Threads
      account. Prompts without displaying the token; does not print it.

For compatibility, a token may still be supplied as an argument, though that
can expose it in shell history. Prints the new token; save it as the GitHub
secret for that account. Never share it.
"""
from getpass import getpass
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


def get(url, params, secrets):
    full = url + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(full, timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:400]
        for s in secrets:
            body = body.replace(s, "***")
        sys.exit("Threads error {}: {}".format(e.code, body))


def main():
    if len(sys.argv) < 2 or len(sys.argv) > 3 or sys.argv[1] not in ("exchange", "refresh", "verify"):
        sys.exit(__doc__)
    token = (sys.argv[2] if len(sys.argv) == 3 else
             getpass("Paste Threads access token: ")).strip()
    if not token:
        sys.exit("No Threads access token provided.")
    if sys.argv[1] == "verify":
        data = get("https://graph.threads.net/v1.0/me",
                   {"fields": "id,username", "access_token": token}, [token])
        print("Threads account: @{} (ID {})".format(data.get("username", "unknown"),
                                                   data.get("id", "unknown")))
        return
    if sys.argv[1] == "exchange":
        secret = (os.environ.get("THREADS_APP_SECRET", "") or
                  getpass("Paste Threads App Secret: ")).strip()
        if not secret:
            sys.exit("No Threads App Secret provided.")
        data = get("https://graph.threads.net/access_token",
                   {"grant_type": "th_exchange_token", "client_secret": secret,
                    "access_token": token}, [token, secret])
    else:
        data = get("https://graph.threads.net/refresh_access_token",
                   {"grant_type": "th_refresh_token", "access_token": token}, [token])
    if "access_token" not in data:
        sys.exit("Unexpected response: " + json.dumps(data)[:300])
    days = int(data.get("expires_in", 0)) // 86400
    print("Valid for about {} days.\n\nTOKEN (save as a GitHub secret, never share):\n".format(days))
    print(data["access_token"])


if __name__ == "__main__":
    main()
