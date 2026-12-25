import httpx

from cookbook.ingest.fetch import PoliteFetcher

ROBOTS = "User-agent: *\nDisallow: /private/\n"


def _fetcher(handler, min_delay=1.0, clock=None, sleep=None):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    kwargs = {}
    if clock:
        kwargs["clock"] = clock
    if sleep:
        kwargs["sleep"] = sleep
    return PoliteFetcher(min_delay=min_delay, client=client, **kwargs)


def _handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/robots.txt":
        return httpx.Response(200, text=ROBOTS)
    return httpx.Response(200, text="<html>ok</html>")


def test_get_blocked_by_robots_returns_none():
    f = _fetcher(_handler, min_delay=0)
    assert f.get("https://site.test/private/recipe") is None
    assert f.get("https://site.test/public/recipe") == "<html>ok</html>"


def test_missing_robots_means_allowed():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text="fine")

    assert _fetcher(handler, min_delay=0).get("https://site.test/a") == "fine"


def test_get_waits_min_delay_between_requests_to_same_host():
    now = [100.0]
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        now[0] += seconds

    f = _fetcher(_handler, min_delay=2.0, clock=lambda: now[0], sleep=sleep)
    f.get("https://site.test/a")
    now[0] += 0.5  # only half a second passes
    f.get("https://site.test/b")
    assert len(slept) >= 1
    assert abs(sum(slept) - 1.5) < 1e-9 or abs(slept[-1] - 1.5) < 1e-9


def test_http_error_returns_none():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return httpx.Response(500)

    assert _fetcher(handler, min_delay=0).get("https://site.test/a") is None


def test_transient_errors_are_retried_then_succeed():
    calls = {"n": 0}

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        calls["n"] += 1
        if calls["n"] < 3:
            raise httpx.ConnectError("temporary failure", request=request)
        return httpx.Response(200, text="finally")

    f = _fetcher(handler, min_delay=0, sleep=lambda s: None)
    assert f.get("https://site.test/a") == "finally"
    assert calls["n"] == 3


def test_404_is_not_retried():
    calls = {"n": 0}

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        calls["n"] += 1
        return httpx.Response(404)

    assert _fetcher(handler, min_delay=0, sleep=lambda s: None).get("https://site.test/a") is None
    assert calls["n"] == 1


def test_unreadable_robots_skips_page_and_is_retried_later():
    state = {"up": False}

    def handler(request):
        if not state["up"]:
            raise httpx.ConnectError("down", request=request)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return httpx.Response(200, text="page")

    f = _fetcher(handler, min_delay=0, sleep=lambda s: None)
    assert f.get("https://site.test/a") is None
    state["up"] = True
    assert f.get("https://site.test/a") == "page"
