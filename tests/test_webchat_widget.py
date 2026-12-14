"""Embeddable web chat widget: loader, iframe page, per-widget settings, abuse limit."""

from __future__ import annotations

from spa.config import settings
from tests.test_api import API
from tests.test_chat_api import _channel, client, spa  # noqa: F401  (fixtures)

WC = f"{API}/public/webchat"


def test_widget_assets_and_default_config(client, spa):
    key = _channel(client, spa, "webchat")["external_id"]

    loader = client.get(f"{WC}/widget.js")
    assert loader.status_code == 200 and loader.headers["content-type"].startswith("text/javascript")
    assert "data-widget" in loader.text
    assert client.get(f"{WC}/assets/frame.js").status_code == 200
    assert client.get(f"{WC}/assets/frame.css").headers["content-type"].startswith("text/css")

    frame = client.get(f"{WC}/{key}/frame")
    assert frame.status_code == 200 and "frame.js" in frame.text
    csp = frame.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "frame-ancestors *" in csp
    assert frame.headers["cache-control"] == "no-store"

    config = client.get(f"{WC}/{key}/config").json()
    assert config["title"] == "Spa Demo" and config["branch_name"] == "Quận 1"
    assert config["ai_enabled"] is True and "trợ lý ảo (AI)" in config["greeting"]
    assert config["color"] == "#4f46e5" and config["privacy_url"] is None

    assert client.get(f"{WC}/wc_unknown/frame").status_code == 404
    assert client.get(f"{WC}/wc_unknown/config").status_code == 404


def test_widget_settings_are_validated(client, spa):
    account = _channel(client, spa, "webchat")
    url = f"{API}/channel-accounts/{account['id']}"

    def patch(widget):
        return client.patch(url, headers=spa["owner"], json={"config": {"widget": widget}})

    for bad in ({"color": "red"}, {"color": "#12345g"},
                {"allowed_origins": ["javascript:alert(1)"]}, {"allowed_origins": ["https://spa.vn/page"]},
                {"allowed_origins": ["https://spa.vn; script-src *"]}, {"allowed_origins": "https://spa.vn"},
                {"privacy_url": "javascript:alert(1)"}, {"greeting": "x" * 501}):
        res = patch(bad)
        assert res.status_code == 422 and res.json()["error"]["code"] == "widget_config_invalid", bad

    saved = patch({"title": " Spa Hoa Mộc ", "greeting": "Chào chị!", "color": "#0D9488",
                   "privacy_url": "https://spa.vn/bao-mat",
                   "allowed_origins": ["https://Spa.vn/", "https://www.spa.vn", "http://localhost:8090", "https://spa.vn"]})
    assert saved.status_code == 200
    assert saved.json()["config"]["widget"] == {
        "title": "Spa Hoa Mộc", "greeting": "Chào chị!", "color": "#0d9488", "privacy_url": "https://spa.vn/bao-mat",
        "allowed_origins": ["https://spa.vn", "https://www.spa.vn", "http://localhost:8090"]}

    key = account["external_id"]
    csp = client.get(f"{WC}/{key}/frame").headers["content-security-policy"]
    assert csp.endswith("frame-ancestors https://spa.vn https://www.spa.vn http://localhost:8090")
    config = client.get(f"{WC}/{key}/config").json()
    assert (config["title"], config["greeting"], config["color"]) == ("Spa Hoa Mộc", "Chào chị!", "#0d9488")

    # Turning the AI off changes the default greeting; the header text is decided by the widget, not the spa.
    client.patch(url, headers=spa["owner"], json={"ai_enabled": False, "config": {}})
    config = client.get(f"{WC}/{key}/config").json()
    assert config["ai_enabled"] is False and "nhân viên" in config["greeting"]

    client.patch(url, headers=spa["owner"], json={"is_active": False})
    assert client.get(f"{WC}/{key}/config").status_code == 404
    assert client.get(f"{WC}/{key}/frame").status_code == 404


def test_new_conversations_are_rate_limited(client, spa, monkeypatch):
    key = _channel(client, spa, "webchat")["external_id"]
    monkeypatch.setattr(settings, "WEBCHAT_MAX_STARTS_PER_10_MIN", 2)
    for _ in range(2):
        assert client.post(f"{WC}/{key}/conversations", json={}).status_code == 201
    res = client.post(f"{WC}/{key}/conversations", json={})
    assert res.status_code == 429 and res.json()["error"]["code"] == "rate_limited"
