"""One-time Google login for the calendar: python3 -m dashboard.google_auth

Run it where you have a browser. It opens Google's consent page, catches the answer with a
tiny web server on this machine, and saves a refresh token that can only read calendar
events. Copy the token to the dashboard's machine like any other secret.
"""

import argparse
import base64
import hashlib
import json
import os
import secrets
import subprocess
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from . import config as settings
from .sources import GOOGLE_TOKEN_URL, _get

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
SCOPE = "https://www.googleapis.com/auth/calendar.events.readonly"


def open_browser(url):
    """Open a graphical browser if there is one. The address is printed in any case.

    Detached from the terminal: without a graphical browser, xdg-open starts a text one such as
    lynx, which would take over the screen and can't run Google's login anyway (no JavaScript).
    """
    subprocess.Popen([sys.executable, "-m", "webbrowser", url], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    parser = argparse.ArgumentParser(prog="dashboard.google_auth", description=__doc__.splitlines()[0])
    parser.add_argument("--config", default=settings.DEFAULT_PATH)
    args = parser.parse_args()
    section = settings.load(args.config)["calendar"]
    client_file = Path(section["client_file"]).expanduser()
    token_file = Path(section["token_file"]).expanduser()

    client = json.loads(client_file.read_text())
    client = client.get("installed", client)
    if "client_secret" not in client:
        sys.exit(f"{client_file} doesn't look like a Desktop app OAuth client from Google")

    # PKCE: proves that whoever trades the code for a token is whoever asked for it
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    answer = {}

    class Catch(BaseHTTPRequestHandler):
        def do_GET(self):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "state" not in query:  # e.g. the browser asking for a favicon
                self.send_response(404)
                self.end_headers()
                return
            answer.update({key: values[0] for key, values in query.items()})
            ok = "code" in answer and answer.get("state") == state
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(("Done, you can close this tab." if ok else "That didn't work, see the terminal.").encode())

        def log_message(self, *args):
            pass

    # Port 0: any free port. Google allows any port on 127.0.0.1 for Desktop app clients
    server = HTTPServer(("127.0.0.1", 0), Catch)
    redirect = f"http://127.0.0.1:{server.server_address[1]}"
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client["client_id"],
        "redirect_uri": redirect,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",  # we want a refresh token, not just an hour's access
        "prompt": "consent",       # without this, a second run gets no refresh token
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
    })
    print(f"Open this address in a browser and allow access:\n\n{url}\n")
    open_browser(url)
    while not answer:
        server.handle_request()
    server.server_close()

    if answer.get("state") != state:
        sys.exit("The answer didn't match the request, try again")
    if "code" not in answer:
        sys.exit(f"Google said: {answer.get('error', 'no code')}")

    token = json.loads(_get(GOOGLE_TOKEN_URL, {}, urllib.parse.urlencode({
        "grant_type": "authorization_code",
        "code": answer["code"],
        "redirect_uri": redirect,
        "client_id": client["client_id"],
        "client_secret": client["client_secret"],
        "code_verifier": verifier,
    }).encode()))
    if "refresh_token" not in token:
        sys.exit("Google sent no refresh token, try again")

    token_file.parent.mkdir(parents=True, exist_ok=True)
    # Readable by you only, from the moment it exists
    fd = os.open(token_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)  # an older file keeps its permissions otherwise
    with os.fdopen(fd, "w") as f:
        json.dump({"refresh_token": token["refresh_token"], "scope": token.get("scope")}, f)
    print(f"Saved the token to {token_file}")


if __name__ == "__main__":
    main()
