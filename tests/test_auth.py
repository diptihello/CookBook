import pytest
from fastapi.testclient import TestClient

from cookbook import auth
from cookbook.app import create_app
from cookbook.assistant import Assistant
from tests.conftest import ScriptedLLM

CODE = "tomato-42"


def _client(store, code=CODE):
    app = create_app(Assistant(store, ScriptedLLM(classify="FIND")), access_code=code, failure_delay=0)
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



def test_wrong_codes_are_slowed_down(store):
    import time
    app = create_app(Assistant(store, ScriptedLLM()), access_code=CODE, failure_delay=0.3)
    c = TestClient(app, follow_redirects=False)
    t = time.monotonic()
    c.post("/login", data={"code": "wrong"})
    assert time.monotonic() - t >= 0.3
    t = time.monotonic()
    assert c.post("/login", data={"code": CODE}).status_code == 303
    assert time.monotonic() - t < 0.3  # the right code is not delayed



def test_service_worker_needs_the_code_too(store):
    assert _client(store).get("/sw.js").status_code == 303


def test_spoofed_host_header_cannot_unlock_private_paths(store):
    c = _client(store)
    for host in ("evil.test/login?", "evil.test/manifest.webmanifest#", "user@evil.test", "evil.test/static/icon.svg?"):
        r = c.post("/chat", json={"session_id": "s", "text": "dal tadka"}, headers={"host": host})
        assert r.status_code in (400, 401), host
        assert r.status_code != 200
    assert c.get("/capabilities", headers={"host": "x/login?"}).status_code in (400, 401)


def test_malformed_host_is_rejected_even_without_an_access_code(store):
    c = _client(store, code=None)
    assert c.get("/capabilities", headers={"host": "a/b"}).status_code == 400
    assert c.get("/capabilities").status_code == 200


def test_auth_decision_uses_the_routed_path(store):
    c = _client(store)
    # Encoded or dotted paths that the router does not treat as /login must stay private.
    for path in ("/login/../capabilities", "/%6cogin/../capabilities", "//capabilities"):
        assert c.get(path).status_code in (303, 401, 404, 307), path


def test_oversized_login_body_is_refused(store):
    c = _client(store)
    assert c.post("/login", content=b"code=" + b"a" * 10_000,
                  headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 413
    assert c.post("/login", data={"code": CODE}).status_code == 303  # normal logins still work



def test_resolve_access_code_trims_and_treats_blank_as_none():
    from cookbook.app import resolve_access_code
    assert resolve_access_code({}) is None
    assert resolve_access_code({"APP_ACCESS_CODE": "   "}) is None
    assert resolve_access_code({"APP_ACCESS_CODE": " abcdefghij1 "}) == "abcdefghij1"


def test_required_access_code_must_be_present_long_and_not_a_pattern():
    import pytest
    from cookbook.app import resolve_access_code
    for env in ({"REQUIRE_ACCESS_CODE": "1"},
                {"REQUIRE_ACCESS_CODE": "1", "APP_ACCESS_CODE": "  "},
                {"REQUIRE_ACCESS_CODE": "1", "APP_ACCESS_CODE": "short"},
                {"REQUIRE_ACCESS_CODE": "1", "APP_ACCESS_CODE": "abcdefghijkl"},        # 12 chars: too short
                {"REQUIRE_ACCESS_CODE": "1", "APP_ACCESS_CODE": "aaaaaaaaaaaaaaaa"},   # long but a pattern
                {"REQUIRE_ACCESS_CODE": "1", "APP_ACCESS_CODE": "ababababababab"}):
        with pytest.raises(RuntimeError, match="APP_ACCESS_CODE"):
            resolve_access_code(env)
    assert resolve_access_code({"REQUIRE_ACCESS_CODE": "1", "APP_ACCESS_CODE": "a-long-enough-code"}) == "a-long-enough-code"
    assert resolve_access_code({"APP_ACCESS_CODE": "short"}) == "short"  # local use: only warned about in the docs


def test_launch_id_header_identifies_this_run(store, monkeypatch):
    monkeypatch.setenv("LAUNCH_ID", "abc123")
    c = _client(store)
    assert c.get("/capabilities").headers["x-launch-id"] == "abc123"  # even on the 401
    monkeypatch.delenv("LAUNCH_ID")
    assert "x-launch-id" not in c.get("/capabilities").headers


def test_many_wrong_guesses_one_after_another_never_lock_out_the_right_code(store):
    c = _client(store)
    for _ in range(40):
        assert c.post("/login", data={"code": "wrong"}).status_code == 401
    good = c.post("/login", data={"code": CODE})
    assert good.status_code == 303 and auth.COOKIE_NAME in good.cookies


def test_gate_is_fixed_size_and_gives_slots_back():
    gate = auth.GuessGate(slots=2)
    assert gate.try_enter() and gate.try_enter() and not gate.try_enter()
    gate.leave()
    assert gate.try_enter() and not gate.try_enter()
    for _ in range(1000):  # refused requests change nothing, so nothing grows
        assert not gate.try_enter()


async def _parallel_logins(store, codes, slots, delay, monkeypatch):
    import asyncio
    import httpx
    calls = []
    real = auth.code_matches

    def counting(code, attempt):
        calls.append(attempt)
        return real(code, attempt)

    monkeypatch.setattr(auth, "code_matches", counting)
    app = create_app(Assistant(store, ScriptedLLM()), access_code=CODE,
                     guess_gate=auth.GuessGate(slots=slots), failure_delay=delay)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", follow_redirects=False) as client:
        results = await asyncio.gather(*[client.post("/login", data={"code": c}) for c in codes])
    return [r.status_code for r in results], calls


@pytest.mark.anyio
async def test_wrong_guesses_beyond_the_slots_are_refused_without_delay(store, monkeypatch):
    statuses, calls = await _parallel_logins(store, [f"wrong{i}" for i in range(6)], slots=2, delay=0.3,
                                             monkeypatch=monkeypatch)
    assert sorted(statuses) == [401, 401, 429, 429, 429, 429]


@pytest.mark.anyio
async def test_the_right_code_gets_in_even_while_every_slot_is_busy(store, monkeypatch):
    # One slot, taken by the first wrong guess; the second wrong guess is refused; the right code still gets in.
    statuses, calls = await _parallel_logins(store, ["wrong1", "wrong2", CODE], slots=1, delay=0.3,
                                             monkeypatch=monkeypatch)
    assert statuses == [401, 429, 303]


@pytest.mark.anyio
async def test_a_right_code_is_never_delayed(store, monkeypatch):
    import time
    t = time.monotonic()
    statuses, _ = await _parallel_logins(store, [CODE], slots=1, delay=0.5, monkeypatch=monkeypatch)
    assert statuses == [303] and time.monotonic() - t < 0.4
