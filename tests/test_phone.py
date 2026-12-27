"""The management app on phones: installable, reachable by a scanned code, and working over the office's plain http."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spa.main import app

WEB = Path(__file__).resolve().parent.parent / "web"


def test_the_staff_app_can_be_kept_on_the_home_screen():
    page = (WEB / "dist" / "index.html").read_text("utf-8")
    manifest = json.loads((WEB / "dist" / "staff.webmanifest").read_text("utf-8"))
    customers = json.loads((WEB / "dist" / "app.webmanifest").read_text("utf-8"))
    assert 'rel="manifest" href="/staff.webmanifest"' in page and "viewport-fit=cover" in page
    assert manifest["display"] == "standalone" and manifest["start_url"] == "/"
    assert manifest["name"] != customers["name"] and manifest["icons"][0]["src"] != customers["icons"][0]["src"]
    for icon in manifest["icons"]:
        assert (WEB / "dist" / icon["src"].lstrip("/")).read_bytes().startswith(b"\x89PNG")


def test_the_built_app_is_the_one_in_the_source():
    """web/dist is committed: a change in web/src without `sh scripts/build_web.sh` would never reach anybody."""
    page = (WEB / "dist" / "index.html").read_text("utf-8")
    scripts = "".join((WEB / "dist" / f.lstrip("/")).read_text("utf-8") for f in re.findall(r'(?:src|href)="(/assets/[^"]+\.js)"', page))
    styles = "".join((WEB / "dist" / f.lstrip("/")).read_text("utf-8") for f in re.findall(r'href="(/assets/[^"]+\.css)"', page))
    assert "Đưa ra màn hình chính" in scripts and "Kế hoạch" in scripts and "getRandomValues" in scripts  # ids without https
    assert "pointer:coarse" in styles.replace(" ", "") and "16px" in styles


@pytest.fixture
def http(world):
    with TestClient(app) as client:
        token = client.post("/api/v1/auth/login", json={"email": "owner@spa.test", "password": "Spa-test-pass-26"}).json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"
        yield client


def test_the_code_to_scan_holds_the_address_and_nothing_else(http):
    code = http.get("/api/v1/auth/phone-code", params={"address": "http://192.168.1.10:8010"})
    assert code.status_code == 200 and "<svg" in code.json()["svg"]
    for bad in ("javascript:alert(1)", "http://a.vn/?token=1", "https://a.vn/path", "ftp://a.vn", ""):
        assert http.get("/api/v1/auth/phone-code", params={"address": bad}).status_code == 422, bad
    http.headers.pop("Authorization")
    assert http.get("/api/v1/auth/phone-code", params={"address": "http://192.168.1.10:8010"}).status_code == 401


def test_an_update_reaches_phones_at_once():
    """The page is asked for again each time; only files with their version in the name are kept."""
    with TestClient(app) as client:
        page = client.get("/")
        assert page.headers["cache-control"] == "no-cache"
        script = re.search(r'src="(/assets/[^"]+\.js)"', page.text)[1]
        assert "immutable" in client.get(script).headers["cache-control"]
        assert client.get("/api/v1/auth/me").headers["cache-control"] == "no-store"
