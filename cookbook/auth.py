"""A simple shared access code, so the app is safe to open through a public tunnel."""
from __future__ import annotations

import hashlib
import hmac
import time

COOKIE_NAME = "cookbook_auth"
COOKIE_MAX_AGE = 30 * 24 * 3600
MAX_FAILURES = 10
GLOBAL_MAX_FAILURES = 30  # across all addresses together
MIN_CODE_LENGTH = 10
FAILURE_DELAY_SECONDS = 1.0  # every wrong guess waits this long before it is answered
WINDOW_SECONDS = 600

# Open without a code: the manifest, icons and the login page itself.
PUBLIC_PATHS = {"/login", "/manifest.webmanifest", "/static/icon-192.png", "/static/icon-512.png", "/static/icon.svg"}

LOGIN_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>My CookBook</title>
<style>
  :root { --bg:#fffaf3; --card:#fff; --ink:#2b2118; --muted:#7a6a5b; --accent:#c2410c; --line:#eadfce; }
  @media (prefers-color-scheme: dark) { :root { --bg:#1b1511; --card:#261e18; --ink:#f4ebe0; --muted:#b3a290; --accent:#f08a4b; --line:#3a2e25; } }
  body { margin:0; min-height:100dvh; display:grid; place-items:center; background:var(--bg); color:var(--ink); font:18px/1.45 system-ui,sans-serif; }
  form { width:min(92vw,360px); background:var(--card); border:1px solid var(--line); border-radius:16px; padding:24px; display:grid; gap:12px; }
  h1 { margin:0; font-size:22px; } p { margin:0; color:var(--muted); }
  input,button { font:inherit; padding:12px 14px; min-height:44px; border-radius:12px; border:1px solid var(--line); }
  input { background:var(--bg); color:var(--ink); } button { background:var(--accent); color:#fff; border-color:var(--accent); cursor:pointer; }
  .error { color:#b91c1c; }
</style></head><body>
<form method="post" action="/login">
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


class FailureLimiter:
    """Stops guessing: too many wrong codes from one address in a short time are refused."""

    def __init__(self, max_failures: int = MAX_FAILURES, window: int = WINDOW_SECONDS, clock=time.monotonic) -> None:
        self.max_failures, self.window, self._clock = max_failures, window, clock
        self._failures: dict[str, list[float]] = {}

    def _recent(self, who: str) -> list[float]:
        now = self._clock()
        recent = [t for t in self._failures.get(who, []) if now - t < self.window]
        self._failures[who] = recent
        return recent

    def blocked(self, who: str) -> bool:
        return len(self._recent(who)) >= self.max_failures

    def record_failure(self, who: str) -> None:
        self._recent(who).append(self._clock())

    def reset(self, who: str) -> None:
        self._failures.pop(who, None)
