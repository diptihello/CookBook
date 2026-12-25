from __future__ import annotations

import logging
import time
from typing import Callable
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

log = logging.getLogger(__name__)

USER_AGENT = "MyCookBookBot/0.1 (personal recipe assistant; polite crawler)"


class PoliteFetcher:
    """Fetches pages respecting robots.txt and a minimum delay per host."""

    def __init__(
        self,
        min_delay: float = 1.0,
        retries: int = 3,
        client: httpx.Client | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.min_delay = min_delay
        self.retries = retries
        self._client = client or httpx.Client(
            headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=True
        )
        self._clock = clock
        self._sleep = sleep
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser | None] = {}

    def get(self, url: str) -> str | None:
        host = urlparse(url).netloc
        if not self._allowed(url, host):
            log.warning("robots.txt disallows %s", url)
            return None
        for attempt in range(1, self.retries + 1):
            self._wait(host)
            try:
                response = self._client.get(url)
                response.raise_for_status()
                return response.text
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code < 500:
                    log.warning("fetch failed for %s: %s", url, exc)
                    return None
                error: Exception = exc
            except httpx.HTTPError as exc:  # network trouble: retry
                error = exc
            finally:
                self._last_request[host] = self._clock()
            log.warning("fetch attempt %d/%d failed for %s: %s", attempt, self.retries, url, error)
            if attempt < self.retries:
                self._sleep(2.0 * attempt)
        return None

    def _wait(self, host: str) -> None:
        last = self._last_request.get(host)
        if last is None:
            return
        remaining = self.min_delay - (self._clock() - last)
        if remaining > 0:
            self._sleep(remaining)

    def _allowed(self, url: str, host: str) -> bool:
        if host not in self._robots:
            scheme = urlparse(url).scheme or "https"
            robots_url = f"{scheme}://{host}/robots.txt"
            parser: RobotFileParser | None = RobotFileParser()
            try:
                response = self._client.get(robots_url)
                self._last_request[host] = self._clock()
                if response.status_code >= 400:
                    parser = None  # no robots.txt means everything is allowed
                else:
                    parser.parse(response.text.splitlines())
            except httpx.HTTPError as exc:
                # Could not read robots.txt: do not guess. Skip for now and ask again next time.
                log.warning("could not read robots.txt for %s: %s", host, exc)
                return False
            self._robots[host] = parser
        parser = self._robots[host]
        return True if parser is None else parser.can_fetch(USER_AGENT, url)
