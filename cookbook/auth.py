"""A simple shared access code, so the app is safe to open through a public tunnel."""
from __future__ import annotations

import hashlib
import hmac
import time

COOKIE_NAME = "cookbook_auth"
COOKIE_MAX_AGE = 30 * 24 * 3600
MAX_PARALLEL_GUESSES = 2   # wrong guesses being slowed at once, across everybody
MIN_CODE_LENGTH = 14       # random, about 72 bits or more: online guessing is hopeless at any speed
MIN_DISTINCT_CHARACTERS = 8
FAILURE_DELAY_SECONDS = 1.0  # a wrong guess holds its slot this long before it is answered

# Open without a code: the manifest, icons, the sign-in picture and the login page itself.
PUBLIC_PATHS = {"/login", "/manifest.webmanifest", "/static/icon-192.png", "/static/icon-512.png", "/static/icon.svg",
                "/static/cook.svg"}

LOGIN_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>My CookBook</title>
<style>
  :root { --bg:#fffaf3; --card:#fff; --ink:#2b2118; --muted:#7a6a5b; --accent:#c2410c; --line:#eadfce; }
  @media (prefers-color-scheme: dark) { :root { --bg:#1b1511; --card:#261e18; --ink:#f4ebe0; --muted:#b3a290; --accent:#f08a4b; --line:#3a2e25; } }
  img { width:100%; height:auto; }
  body { margin:0; box-sizing:border-box; padding:16px 0; min-height:100dvh; display:grid; place-items:center; background:var(--bg); color:var(--ink); font:18px/1.45 system-ui,sans-serif; }
  form { box-sizing:border-box; width:min(92vw,360px); background:var(--card); border:1px solid var(--line); border-radius:16px; padding:24px; display:grid; gap:12px; }
  h1 { margin:0; font-size:22px; } p { margin:0; color:var(--muted); }
  input,button { font:inherit; padding:12px 14px; min-height:44px; border-radius:12px; border:1px solid var(--line); }
  input { background:var(--bg); color:var(--ink); } button { background:var(--accent); color:#fff; border-color:var(--accent); cursor:pointer; }
  .error { color:#b91c1c; }
</style></head><body>
<form method="post" action="/login">
  <img src="/static/cook.svg" alt="A woman multitasking while cooking">
  <h1>My CookBook</h1>
  <p>Enter the access code to continue.</p>
  %ERROR%
  <input name="code" type="password" autocomplete="current-password" aria-label="Access code" autofocus required>
  <button type="submit">Open</button>
</form></body></html>"""


def token_for(code: str) -> str:
    """The cookie value that proves the code was entered. Changes if the code changes."""
    return hmac.new(code.encode(), b"my-cookbook-session", hashlib.sha256).hexdigest()


def is_authorised(code: str, cookie_value: str | None) -> bool:
    return bool(cookie_value) and hmac.compare_digest(cookie_value, token_for(code))


def code_matches(code: str, attempt: str) -> bool:
    return hmac.compare_digest(hashlib.sha256(code.encode()).digest(), hashlib.sha256(attempt.encode()).digest())


def is_strong_enough(code: str) -> bool:
    """Long enough and not a repeated pattern. (The best code is a random one.)"""
    return len(code) >= MIN_CODE_LENGTH and len(set(code)) >= MIN_DISTINCT_CHARACTERS


class GuessGate:
    """Limits how many wrong guesses are being handled at once, using a fixed amount of memory.

    Each wrong guess takes a slot for a moment (the delay before it is answered). When all slots are
    busy, further wrong guesses are refused straight away. The right code never needs a slot, so
    nobody can lock the owner out, and open sessions (cookies) never come through here at all.
    """

    def __init__(self, slots: int = MAX_PARALLEL_GUESSES) -> None:
        self._free = slots

    def try_enter(self) -> bool:
        # No await in here, so on the event loop this check-and-take cannot be interleaved.
        if self._free > 0:
            self._free -= 1
            return True
        return False

    def leave(self) -> None:
        self._free += 1
