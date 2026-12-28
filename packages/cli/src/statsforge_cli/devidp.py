"""A tiny OIDC provider for local development. No passwords, so it only listens on this machine."""

import base64
import hashlib
import json
import secrets
from html import escape
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from tornado import web

CLIENT_ID, CLIENT_SECRET = "statsforge-dev", "dev-only-not-a-secret"

USERS = {
    "ana": ["statsforge:retail-banking:fraud-analytics:member"],
    "ben": ["statsforge:commercial-banking:credit-risk:member"],
    "cam": [
        "statsforge:retail-banking:fraud-analytics:admin",
        "statsforge:commercial-banking:credit-risk:member",
    ],
    "dee": [],
    "fay": ["statsforge:retail-banking:fraud-analytics:reader"],
    "eli": ["statsforge:retail-banking:not-set-up-yet:member"],
}


def make_app(callback_url: str, users_file: Path) -> web.Application:
    codes, tokens = {}, {}
    if not users_file.exists():
        users_file.write_text(json.dumps(USERS, indent=2))

    def load_users():
        # Read every time, so editing the file shows what a role change does.
        return json.loads(users_file.read_text())

    class Authorize(web.RequestHandler):
        def get(self):
            if self.get_argument("redirect_uri") != callback_url or self.get_argument("client_id") != CLIENT_ID:
                raise web.HTTPError(400, "Unknown client or redirect address")
            users = load_users()
            user = self.get_argument("user", None)
            if user not in users:
                links = "".join(
                    f'<li><a href="{escape("?" + urlencode({**self._query(), "user": name}))}">{escape(name)}</a>: '
                    f"{escape(', '.join(grants) or 'no access')}</li>"
                    for name, grants in users.items()
                )
                self.finish(f"<!doctype html><title>Development sign-in</title><h1>Sign in as</h1><ul>{links}</ul>")
                return
            code = secrets.token_urlsafe()
            codes[code] = (user, self.get_argument("code_challenge", None))
            self.redirect(callback_url + "?" + urlencode({"code": code, "state": self.get_argument("state")}))

        def _query(self):
            return {name: self.get_argument(name) for name in self.request.arguments}

    class Token(web.RequestHandler):
        def check_xsrf_cookie(self):
            pass

        def post(self):
            user, challenge = codes.pop(self.get_argument("code"), (None, None))
            verifier = self.get_argument("code_verifier", "")
            digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
            if user is None or (challenge and not secrets.compare_digest(challenge, digest)):
                raise web.HTTPError(400, "Invalid code")
            token = secrets.token_urlsafe()
            tokens[token] = user
            self.finish({"access_token": token, "token_type": "Bearer", "expires_in": 86400})

    class UserInfo(web.RequestHandler):
        def get(self):
            user = tokens.get(self.request.headers.get("Authorization", "").removeprefix("Bearer "))
            if user is None:
                raise web.HTTPError(401)
            self.finish({"sub": user, "entitlements": load_users().get(user, [])})

    return web.Application([("/authorize", Authorize), ("/token", Token), ("/userinfo", UserInfo)])


def serve(url: str, callback_url: str, users_file: Path):
    parts = urlsplit(url)
    if parts.hostname != "127.0.0.1":
        raise SystemExit("The development IdP only listens on 127.0.0.1.")
    return make_app(callback_url, users_file).listen(parts.port, address="127.0.0.1")
