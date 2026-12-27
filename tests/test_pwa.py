import json
import struct
from pathlib import Path

from fastapi.testclient import TestClient

from cookbook.app import create_app
from cookbook.assistant import Assistant
from tests.conftest import ScriptedLLM

WEB = Path(__file__).resolve().parent.parent / "web"


def _client(store):
    return TestClient(create_app(Assistant(store, ScriptedLLM())))


def test_manifest_is_installable(store):
    r = _client(store).get("/manifest.webmanifest")
    assert r.status_code == 200 and "manifest+json" in r.headers["content-type"]
    m = r.json()
    assert m["display"] == "standalone" and m["start_url"] == "/" and m["name"] and m["short_name"]
    sizes = {i["sizes"] for i in m["icons"]}
    assert {"192x192", "512x512"} <= sizes


def test_icons_are_real_pngs_of_the_declared_size(store):
    c = _client(store)
    for size in (192, 512):
        data = c.get(f"/static/icon-{size}.png").content
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", data[16:24])
        assert (width, height) == (size, size)


def test_service_worker_is_served_as_javascript_without_caching(store):
    r = _client(store).get("/sw.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    assert r.headers["cache-control"] == "no-cache" and "fetch" in r.text


def test_page_links_manifest_and_icons_and_registers_the_worker():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for needle in ('rel="manifest"', "apple-touch-icon", 'name="theme-color"', "serviceWorker.register", "wakeLock", "unlockAudio"):
        assert needle in html
    json.loads((WEB / "manifest.webmanifest").read_text(encoding="utf-8"))


def test_illustration_shows_on_sign_in_before_the_code_is_entered(store):
    c = TestClient(create_app(Assistant(store, ScriptedLLM()), access_code="abcd1234efgh5678"))
    assert "/static/cook.svg" in c.get("/login").text
    r = c.get("/static/cook.svg")
    assert r.status_code == 200 and "svg" in r.headers["content-type"]


def test_dish_suggestions_match_the_recipes_we_have():
    from cookbook.ingest.targets import TARGET_RECIPES
    page = (WEB / "index.html").read_text(encoding="utf-8")
    for target in TARGET_RECIPES:
        assert f'data-dish="{target.name}"' in page


def test_page_reads_replies_with_the_browser_voice_not_the_server():
    page = (WEB / "index.html").read_text(encoding="utf-8")
    assert "speechSynthesis" in page and "speak=false" in page
    assert "speak: true" not in page and "audio_b64" not in page


def test_dish_list_stays_on_screen_during_a_conversation():
    from cookbook.ingest.targets import TARGET_RECIPES
    page = (WEB / "index.html").read_text(encoding="utf-8")
    menu = page[page.index('<nav id="menu"'):page.index("</nav>")]
    for target in TARGET_RECIPES:  # in the menu, not in the welcome screen that chatting hides
        assert f'data-dish="{target.name}"' in menu
        assert page.count(f'data-dish="{target.name}"') == 1
