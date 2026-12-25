from fastapi.testclient import TestClient

from cookbook import auth
from cookbook.app import create_app
from cookbook.assistant import Assistant
from tests.conftest import ScriptedLLM

CODE = "tomato-42"


def _client(store, code=CODE):
    app = create_app(Assistant(store, ScriptedLLM(classify="FIND")), access_code=code)
    return TestClient(app, follow_redirects=False)


def test_no_code_configured_leaves_the_app_open(store):
    c = _client(store, code=None)
    assert c.get("/").status_code == 200
    assert c.post("/chat", json={"session_id": "s", "text": "dal tadka"}).status_code == 200


def test_page_redirects_to_login_and_api_is_refused_without_the_code(store):
    c = _client(store)
    r = c.get("/")
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert c.post("/chat", json={"session_id": "s", "text": "dal tadka"}).status_code == 401
    assert c.post("/ask?session_id=s", content=b"x").status_code == 401
    assert c.get("/capabilities").status_code == 401
    assert c.get("/static/index.html").status_code == 401


def test_login_page_manifest_and_icons_are_public(store):
    c = _client(store)
    assert c.get("/login").status_code == 200
    assert c.get("/manifest.webmanifest").status_code == 200
    assert c.get("/static/icon-192.png").status_code == 200
    assert c.get("/static/icon-512.png").status_code == 200


def test_wrong_code_is_refused_and_right_code_opens_the_app(store):
    c = _client(store)
    bad = c.post("/login", data={"code": "nope"})
    assert bad.status_code == 401 and "not right" in bad.text and auth.COOKIE_NAME not in bad.cookies
    good = c.post("/login", data={"code": CODE})
    assert good.status_code == 303 and good.headers["location"] == "/"
    assert auth.COOKIE_NAME in good.cookies
    c.cookies.set(auth.COOKIE_NAME, good.cookies[auth.COOKIE_NAME])
    assert c.get("/").status_code == 200
    assert c.post("/chat", json={"session_id": "s", "text": "dal tadka"}).status_code == 200


def test_a_cookie_made_for_another_code_is_refused(store):
    c = _client(store)
    c.cookies.set(auth.COOKIE_NAME, auth.token_for("some-other-code"))
    assert c.get("/capabilities").status_code == 401
    c.cookies.set(auth.COOKIE_NAME, "garbage")
    assert c.get("/capabilities").status_code == 401


def test_cookie_is_secure_behind_https_and_httponly(store):
    c = _client(store)
    r = c.post("/login", data={"code": CODE}, headers={"x-forwarded-proto": "https"})
    header = r.headers["set-cookie"].lower()
    assert "httponly" in header and "secure" in header and "samesite=lax" in header


def test_too_many_wrong_codes_are_blocked_even_for_the_right_code(store):
    c = _client(store)
    for _ in range(auth.MAX_FAILURES):
        assert c.post("/login", data={"code": "wrong"}).status_code == 401
    blocked = c.post("/login", data={"code": CODE})
    assert blocked.status_code == 429 and auth.COOKIE_NAME not in blocked.cookies


def test_limiter_forgets_old_failures_and_resets_on_success():
    now = [0.0]
    lim = auth.FailureLimiter(max_failures=2, window=100, clock=lambda: now[0])
    lim.record_failure("a")
    lim.record_failure("a")
    assert lim.blocked("a") and not lim.blocked("b")
    now[0] = 101.0
    assert not lim.blocked("a")
    lim.record_failure("a")
    lim.reset("a")
    lim.record_failure("a")
    assert not lim.blocked("a")


def test_service_worker_needs_the_code_too(store):
    assert _client(store).get("/sw.js").status_code == 303
