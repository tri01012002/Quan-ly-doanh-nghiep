"""The clinic's own website: its form and bookings land in the CRM, and nothing else of the CRM answers there."""

from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from spa.config import settings
from spa.models import Booking, Customer, StaffNotification, WebLead
from spa.services import catalog, clinic_site, employees, setup, shifts, web_leads
from spa.website import create_website
from tests.conftest import vn

SITE = "/api/v1/site"
FORM = {"full_name": "Trần Thử", "phone": "0903 777 888", "consent": True, "elapsed_seconds": 20, "service": "tong-quat",
        "interest": "Nha khoa tổng quát", "page": "/dich-vu/tong-quat"}


@pytest.fixture
def site(world, monkeypatch):
    w = world
    web_leads.limiter.reset()
    clinic_site.lookups.reset()
    monkeypatch.setattr(settings, "WEBSITE_BRANCH_ID", w.branch_id)
    w.scale = catalog.create_service(w.session, w.owner, code="SCALE", name="Lấy cao răng", category="dental",
                                     duration_minutes=30, price_vnd=300_000, resource_types=[])
    dentist = employees.create_employee(w.session, w.owner, branch_id=w.branch_id, code="BS9", full_name="BS. Thử",
                                        department="doctor")
    employees.set_skills(w.session, w.owner, dentist.id, [(w.scale.id, 3)])
    shifts.create_shifts(w.session, w.owner, [{"employee_id": dentist.id, "start_at": vn(9, day=15), "end_at": vn(11, day=15)}])
    setup.update_branch(w.session, w.owner, w.branch_id, phone="0236 111 222",
                        opening_hours={str(d): [["08:00", "20:00"]] for d in range(7)})
    with TestClient(create_website("danama")) as client:
        w.http = client
        yield w


def _count(w, model):
    w.session.expire_all()
    return w.session.execute(select(func.count()).select_from(model)).scalar_one()


def _slots(w, service="tong-quat", day="2026-12-15"):
    return w.http.get(f"{SITE}/slots", params={"service": service, "day": day}).json()["slots"]


def _send(w, key="site-key-0001", **over):
    return w.http.post(f"{SITE}/requests", json={**FORM, "submission_key": key, **over})


def test_details_follow_the_branch_and_only_priced_services_are_bookable(site):
    info = site.http.get(f"{SITE}/info").json()
    assert info["hours"] == "Thứ 2 - Chủ nhật: 08:00–20:00" and info["phone"].replace(" ", "") == "0236111222"
    assert info["bookable"] == ["tong-quat"] and "Nha khoa Danama" in info["policy"]["text"]


def test_a_free_time_is_booked_once_and_leaves_the_list(site):
    w = site
    free = _slots(w)
    assert [s["time"] for s in free] == ["09:00", "09:30", "10:00", "10:30"]
    first = _send(w, start_at=free[1]["start_at"])
    assert first.status_code == 201 and first.json()["booked"] is True
    assert _send(w, start_at=free[1]["start_at"]).json() == first.json()  # pressed twice
    booking = w.session.execute(select(Booking)).scalars().one()
    assert (booking.status, booking.channel, booking.service_id) == ("confirmed", "website", w.scale.id)
    customer = w.session.get(Customer, booking.customer_id)
    assert (customer.phone, customer.source, customer.branch_id) == ("0903777888", "website", w.branch_id)
    assert _count(w, StaffNotification) > 0 and [s["time"] for s in _slots(w)] == ["09:00", "10:00", "10:30"]


def test_a_lost_time_keeps_the_customer_and_another_time_works(site):
    w = site
    start = _slots(w)[0]["start_at"]
    assert _send(w, "site-key-000a", start_at=start).json()["booked"]
    lost = _send(w, "site-key-000b", phone="0903777999", start_at=start)
    assert (lost.status_code, lost.json()["error"]["code"]) == (409, "slot_taken")
    assert w.session.execute(select(Customer).where(Customer.phone == "0903777999")).scalars().one()
    assert _send(w, "site-key-000b", phone="0903777999", start_at=_slots(w)[0]["start_at"]).json()["booked"]
    assert _count(w, WebLead) == 2


def test_without_a_time_it_is_a_request(site):
    w = site
    r = _send(w, service="veneer", wish="Thứ 3, 15/12, Buổi sáng", message="Răng hơi thưa", branch_id="anything")
    assert r.json() == {"received": True, "booked": False} and _count(w, Booking) == 0
    lead = w.session.execute(select(WebLead)).scalars().one()
    assert lead.branch_id == w.branch_id and lead.message == "Muốn đến: Thứ 3, 15/12, Buổi sáng\nRăng hơi thưa"
    assert _send(w, "site-key-0002", service="veneer", start_at="2026-12-15T09:00:00+07:00").status_code == 422


def test_bots_and_hoarders_book_nothing_and_are_not_told(site):
    w = site
    free = _slots(w)
    assert _send(w, "site-key-bot1", website="x", start_at=free[0]["start_at"]).json() == {"received": True, "booked": False}
    assert _count(w, Booking) == 0
    for i in range(clinic_site.MAX_UPCOMING):
        assert _send(w, f"site-key-h{i:03d}", start_at=free[i]["start_at"]).json()["booked"]
    assert _send(w, "site-key-h999", start_at=free[3]["start_at"]).json() == {"received": True, "booked": False}
    assert _count(w, Booking) == clinic_site.MAX_UPCOMING


def test_form_problems_per_field_and_days_out_of_range(site):
    r = _send(site, phone="12", consent=False)
    assert r.status_code == 422 and r.json()["error"]["details"]["fields"] == {"phone": "invalid", "consent": "required"}
    assert _slots(site, day="2026-12-13") == [] and _slots(site, day="2027-06-01") == [] and _slots(site, "veneer") == []


def test_only_the_website_answers(site):
    http = site.http
    page = http.get("/dich-vu/implant")
    assert "<title>Trồng răng Implant | Nha khoa Danama</title>" in page.text and "data-live" in page.text
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"] and page.headers["x-robots-tag"] == "noindex"
    assert http.get("/khong-co").status_code == 404
    for path in ("/api/v1/customers", "/api/v1/auth/me", "/docs", "/openapi.json", "/app.html"):
        assert http.get(path).status_code == 404
    assert http.post("/api/v1/auth/login", json={}).status_code in (404, 405)
    for asset in ("/style.css", "/app.js", "/logo.png", "/shared/data.js", "/shared/posts.js", "/photos/implant.jpg"):
        assert http.get(asset).status_code == 200


def test_the_second_design_is_the_same_site_with_another_look(site):
    """websites/danama-v2 on its own port: same details, pages and form; a time taken on one is taken on the other."""
    w = site
    with TestClient(create_website("danama", "v2")) as second:
        page = second.get("/dich-vu/implant")
        assert page.status_code == 200 and "Trồng răng Implant | Nha khoa Danama" in page.text and "data-live" in page.text
        assert page.text != w.http.get("/dich-vu/implant").text
        for path in ("app.js", "style.css", "logo.png", "photos/implant.jpg", "shared/data.js", "noi-dung.js", "video/poster.jpg"):
            assert second.get(f"/{path}").status_code == 200, path
        part = second.get("/video/gioi-thieu.mp4", headers={"Range": "bytes=0-99"})  # Safari plays only what it can ask for in parts
        assert part.status_code == 206 and part.headers["content-type"] == "video/mp4" and len(part.content) == 100
        assert second.get("/api/v1/customers").status_code == 404 and second.get(f"{SITE}/info").json() == w.http.get(f"{SITE}/info").json()
        first = _slots(w)[0]
        sent = second.post(f"{SITE}/requests", json={**FORM, "submission_key": "site-key-v2-1", "start_at": first["start_at"]})
        assert sent.status_code == 201 and sent.json()["booked"]
        assert first["start_at"] not in [s["start_at"] for s in _slots(w)]
    with pytest.raises(RuntimeError):
        create_website("danama", "khong-co")


def _data(text: str) -> list[dict]:
    return json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', text)[1])


def test_apec_has_its_own_site_on_the_same_crm(site, monkeypatch):
    """websites/apec-v2: APEC's name, address and icon, and its visitors land in APEC's branch."""
    w = site
    monkeypatch.setattr(settings, "WEBSITE_URL", "https://apec.example")
    with TestClient(create_website("apec", "v2")) as http:
        page = http.get("/dich-vu/tong-quat").text
        assert "Nha Khoa Quốc Tế APEC" in re.search("<title>(.*?)</title>", page)[1] and "Danama" not in page
        for url in re.findall("<loc>https://apec.example(.*?)</loc>", http.get("/sitemap.xml").text):
            assert http.get(url or "/").status_code == 200, url
        folder = SITES_DIR / "apec-v2"
        assert http.get("/icon-48.png").content == (folder / "icon-48.png").read_bytes() == http.get("/favicon.ico").content
        assert w.http.get("/icon-48.png").content == (SITES_DIR / "shared" / "brand" / "icon-48.png").read_bytes()
        for photo in set(re.findall(r'"(photos/[\w-]+\.jpg)"', re.sub(r"^\s*//.*$", "", (folder / "app.js").read_text("utf-8") + (folder / "noi-dung.js").read_text("utf-8"), flags=re.M))):
            if "khach-" not in photo:  # customers' photos are not in the repository
                assert http.get(f"/{photo}").status_code == 200, photo
        start = http.get(f"{SITE}/slots", params={"service": "tong-quat", "day": "2026-12-15"}).json()["slots"][0]["start_at"]
        sent = http.post(f"{SITE}/requests", json={**FORM, "submission_key": "apec-key-0001", "start_at": start})
        assert sent.status_code == 201 and sent.json()["booked"]
    assert w.session.execute(select(Booking)).scalars().one().branch_id == w.branch_id


def test_search_engines_and_shared_links_get_the_real_address(site, monkeypatch):
    http = site.http
    monkeypatch.setattr(settings, "WEBSITE_URL", "https://danama.example/")
    post = http.get(re.search(r"danama\.example(/kien-thuc/[\w-]+)<", http.get("/sitemap.xml").text)[1]).text
    clinic, article = _data(post)
    assert clinic["@type"] == "Dentist" and clinic["telephone"].replace(" ", "") == "0236111222"
    assert len(clinic["openingHoursSpecification"]) == 7 and article["@type"] == "Article"
    assert f'<link rel="canonical" href="{article["mainEntityOfPage"]}">' in post
    assert '<meta property="og:image" content="https://danama.example/og.jpg">' in post
    assert f"<h1>{article['headline']}</h1>" in post and post.count("<h2>") > 1  # readable without scripts
    assert "claude:search" not in http.get("/").text
    missing = http.get("/khong-co")
    assert missing.status_code == 404 and "canonical" not in missing.text
    for path in ("/favicon.ico", "/og.jpg", "/shared/brand/icon-180.png"):
        assert http.get(path).headers["content-type"].startswith("image/")
    for path in re.findall(r'(?:src|href)="((?:\.\./shared/)?[\w-]+\.(?:js|css)\?v=\w+)"', http.get("/").text):
        assert http.get("/" + path.replace("../", "")).status_code == 200, path


def test_the_page_opens_before_the_crm_is_set_up(site, monkeypatch):
    monkeypatch.setattr(settings, "WEBSITE_BRANCH_ID", "khong-co")
    page = site.http.get("/")
    assert page.status_code == 200 and _data(page.text)[0]["telephone"] == "0935 668 313"


def test_only_the_live_site_is_open_to_search_engines(site, monkeypatch):
    assert "Disallow: /" in site.http.get("/robots.txt").text
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    with TestClient(create_website("danama")) as live:
        assert "Allow: /" in live.get("/robots.txt").text and "x-robots-tag" not in live.get("/").headers


def test_the_production_setup_carries_the_website():
    """The image has the files of both designs, Caddy knows the domain, and an empty WEBSITE_DOMAIN stays valid."""
    root = Path(__file__).resolve().parent.parent
    image, compose, caddy = ((root / f).read_text("utf-8") for f in ("Dockerfile", "docker-compose.prod.yml", "deploy/Caddyfile"))
    for folder in ("shared", "danama", "danama-v2", "apec-v2"):
        assert f"COPY websites/{folder} " in image and (root / "websites" / folder).is_dir()
    assert "spa.website:app" in compose and "{$WEBSITE_ADDRESS}" in caddy and "reverse_proxy website:8001" in caddy
    assert "${WEBSITE_DOMAIN:-http://" in compose


def test_a_crowd_waits_its_turn_instead_of_stopping_the_site(site):
    """More visitors at once than database connections: they used to hold connections and threads against each other."""
    start = time.monotonic()
    with ThreadPoolExecutor(120) as crowd:
        answers = list(crowd.map(lambda _: site.http.get(f"{SITE}/info").status_code, range(360)))
    assert set(answers) == {200} and time.monotonic() - start < 25


# ------------------------------------------------------------------ the English edition of the second design (/en)

SITES_DIR = Path(__file__).resolve().parent.parent / "websites"
VIETNAMESE = re.compile("[ăâđêôơưàáạảãèéẹẻẽìíịỉĩòóọỏõùúụủũỳýỵỷỹằắặẳẵầấậẩẫềếệểễồốộổỗờớợởỡừứựửữ]", re.I)


def _english(name: str) -> dict:
    text = (SITES_DIR / "danama-v2" / name).read_text("utf-8")
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


def test_every_page_has_an_english_address_and_each_edition_names_the_other(site, monkeypatch):
    monkeypatch.setattr(settings, "WEBSITE_URL", "https://danama.example")
    with TestClient(create_website("danama", "v2")) as http:
        urls = [u.removeprefix("https://danama.example") for u in re.findall("<loc>(.*?)</loc>", http.get("/sitemap.xml").text)]
        english = [u for u in urls if u == "/en" or u.startswith("/en/")]
        assert len(english) * 2 == len(urls) == len(set(urls))
        for url in english:
            page = http.get(url)
            assert page.status_code == 200 and '<html lang="en" data-live>' in page.text, url
            title = re.search("<title>(.*?)</title>", page.text)[1]
            assert "Danama Dental Clinic" in title and not VIETNAMESE.search(title), url
            assert not VIETNAMESE.search(re.sub("2 Tháng 9", "", page.text[page.text.index("<main"):page.text.index("</main>")])), url
            other = re.search('hreflang="vi" href="https://danama.example(.*?)"', page.text)[1]
            back = http.get(other)
            assert f'hreflang="en" href="https://danama.example{url}"' in back.text and '<html lang="vi" data-live>' in back.text
            assert "en.js" in page.text and '"en.js' not in back.text  # Vietnamese visitors do not download the translation
        assert http.get("/en/khong-co").status_code == 404 and '<html lang="en"' in http.get("/en/khong-co").text
        for file in ("og-en.jpg", "video/danama-en.mp4", "video/poster-en.jpg", "en.js", "en-links.js"):
            assert http.get(f"/{file}").status_code == 200, file
    assert site.http.get("/en").status_code == 404  # the first design has no English edition


def test_no_sentence_is_left_without_english():
    """Changing a Vietnamese sentence without its line in en.js would show Vietnamese on the English pages."""
    words, patterns = _english("en.js")["words"], [re.compile(p) for p, _ in _english("en.js")["patterns"]]
    posts, wanted = (SITES_DIR / "shared" / "posts.js").read_text("utf-8"), set()
    for post in json.loads(posts[posts.index("["):posts.rindex("]") + 1]):
        wanted |= {post["group"], post["title"], post["summary"], *(h for h, _ in post["body"]), *(p for _, ps in post["body"] for p in ps)}
    for file in ("shared/data.js", "danama-v2/app.js", "danama-v2/index.html"):
        text = re.sub(r"^\s*//.*$|<meta name=\"claude.*$|/\*.*?\*/", "", (SITES_DIR / file).read_text("utf-8"), flags=re.M)
        if file == "shared/data.js":
            text = text.split("const ARTICLES")[0] + text[text.index("const FAQ"):]  # ARTICLES is the first draft's
        for part in re.findall(r"'([^'\n]*)'", text) + re.findall(r">([^<>`]*)<", text):
            for piece in re.split(r"[<>`]|\$\{[^}]*\}", part):
                if VIETNAMESE.search(piece):
                    wanted.add(piece.strip())
    days = {"Chủ nhật", "Tiếng Việt", "Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7"}
    missing = {w for w in wanted if w not in words and w not in days and not any(p.search(w) or w in p.pattern for p in patterns)}
    assert not missing
    assert not [v for v in words.values() if VIETNAMESE.search(v.replace("2 Tháng 9", ""))]


def test_an_english_visitor_books_and_the_desk_reads_vietnamese(site):
    w = site
    info = w.http.get(f"{SITE}/info", params={"lang": "en"}).json()
    assert info["hours"] == "Mon - Sun: 08:00–20:00" and info["policy"]["title"] == "Privacy policy"
    assert "Danama Dental Clinic" in info["policy"]["text"] and not VIETNAMESE.search(info["policy"]["text"])
    sent = _send(w, "site-key-en01", language="en", phone="+44 7911 123 456", full_name="Emma Wilson", start_at=_slots(w)[0]["start_at"])
    assert sent.status_code == 201 and sent.json()["booked"]
    lead = w.session.execute(select(WebLead)).scalars().one()
    assert (lead.language, lead.country, lead.phone) == ("en", "GB", "+447911123456")
    assert lead.message.startswith("Khách dùng website tiếng Anh") and "Muốn đến: 09:00" in lead.message
    assert "tiếng Anh" in w.session.execute(select(Booking)).scalars().one().note
    assert _send(w, "site-key-vi01", phone="0903777111").status_code == 201
    assert "tiếng Anh" not in (w.session.execute(select(WebLead).where(WebLead.phone == "0903777111")).scalars().one().message or "")


ABROAD = {"en": "en", "ko": "ko", "zh": "zh-Hans", "ja": "ja", "ru": "ru"}


def _edition(lang: str) -> dict:
    text = (SITES_DIR / "apec-v2" / f"{lang}.js").read_text("utf-8")
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


def test_apec_has_every_page_in_six_languages(site, monkeypatch):
    monkeypatch.setattr(settings, "WEBSITE_URL", "https://apec.example")
    with TestClient(create_website("apec", "v2")) as http:
        urls = [u.removeprefix("https://apec.example") for u in re.findall("<loc>(.*?)</loc>", http.get("/sitemap.xml").text)]
        assert len(urls) == len(set(urls))
        for lang, code in ABROAD.items():
            mine = [u for u in urls if u == f"/{lang}" or u.startswith(f"/{lang}/")]
            assert len(mine) * 6 == len(urls)
            for url in mine:
                page = http.get(url)
                assert page.status_code == 200 and f'<html lang="{code}" data-live>' in page.text, url
                assert not VIETNAMESE.search(page.text[page.text.index("<main"):page.text.index("</main>")]), url
                assert f'<script src="{lang}.js?' in page.text and page.text.count("hreflang=") == 7, url
            assert http.get(f"/{lang}/khong-co").status_code == 404 and http.get(f"/{lang}.js").status_code == 200
        home = http.get("/")
        assert "https://www.google.com" in home.headers["content-security-policy"] and '<html lang="vi" data-live>' in home.text
        assert not re.search(r'src="(en|ko|zh|ja|ru)\.js', home.text)  # Vietnamese visitors do not download translations


def test_apec_has_no_sentence_without_its_five_translations():
    posts, wanted = (SITES_DIR / "shared" / "posts.js").read_text("utf-8"), set()
    for post in json.loads(posts[posts.index("["):posts.rindex("]") + 1]):
        wanted |= {post["group"], post["title"], post["summary"], *(h for h, _ in post["body"]), *(p for _, ps in post["body"] for p in ps)}
    for file in ("shared/data.js", "apec-v2/app.js", "apec-v2/index.html"):
        text = re.sub(r"^\s*//.*$|/\*.*?\*/", "", (SITES_DIR / file).read_text("utf-8"), flags=re.M)
        if file == "shared/data.js":
            text = text.split("const ARTICLES")[0] + text[text.index("const FAQ"):]
        for part in re.findall(r"'([^'\n]*)'", text) + re.findall(r">([^<>`\n]*)<", text):
            wanted |= {p.strip().replace("&amp;", "&") for p in re.split(r"[<>`]|\$\{[^}]*\}", part) if VIETNAMESE.search(p) and "${" not in p}
    wanted -= {"Chủ nhật", "Tiếng Việt", "Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7"}
    first = _edition("en")
    for lang in ABROAD:
        words, patterns = _edition(lang)["words"], _edition(lang)["patterns"]
        assert not {w for w in wanted if w not in words and not any(re.search(p, w) or w in p for p, _ in patterns)}, lang
        assert words.keys() == first["words"].keys() and [p for p, _ in patterns] == [p for p, _ in first["patterns"]], lang
        assert not [v for v in (*words.values(), *(v for _, v in patterns)) if not v or VIETNAMESE.search(v)], lang


def test_visitors_of_each_language_get_their_details_and_the_desk_reads_vietnamese(site):
    w = site
    for lang, day in {"ko": "월", "zh": "周一", "ja": "月", "ru": "Пн"}.items():
        info = w.http.get(f"{SITE}/info", params={"lang": lang}).json()
        assert info["hours"].startswith(day) and not VIETNAMESE.search(info["policy"]["title"] + info["policy"]["text"])
    assert w.http.get(f"{SITE}/info", params={"lang": "xx"}).status_code == 422
    sent = _send(w, "site-key-ko01", language="ko", phone="+82 10 1234 5678", full_name="김민수", start_at=_slots(w)[0]["start_at"])
    assert sent.status_code == 201 and sent.json()["booked"]
    lead = w.session.execute(select(WebLead)).scalars().one()
    assert lead.language == "ko" and lead.message.startswith("Khách dùng website tiếng Hàn, nên liên hệ bằng tiếng Hàn")
    assert "website tiếng Hàn" in w.session.execute(select(Booking)).scalars().one().note


def test_offers_box_takes_a_phone_or_an_email(site):
    w = site

    def join(key, contact, **over):
        return w.http.post(f"{SITE}/subscribe", json={"submission_key": key, "contact": contact, "language": "vi", "elapsed_seconds": 20, **over})

    people = _count(w, Customer)
    assert join("news-key-01", "0903 555 666").json() == join("news-key-01", "0903 555 666").json() == {"received": True}
    customer = w.session.execute(select(Customer).where(Customer.phone == "0903555666")).scalars().one()
    assert customer.marketing_consent and _count(w, Customer) == people + 1
    w.ctx_for("manager")
    told = _count(w, StaffNotification)
    # An email is kept and staff are told, but it is not a customer; the same address again adds nothing.
    assert join("news-key-02", "Lan@example.com", language="ru").status_code == join("news-key-03", "Lan@example.com").status_code == 201
    lead = w.session.execute(select(WebLead).where(WebLead.email == "Lan@example.com")).scalars().one()
    assert lead.customer_id is None and lead.language == "ru" and "Lan@example.com" in lead.message and "tiếng Nga" in lead.message
    assert _count(w, Customer) == people + 1 and _count(w, StaffNotification) == told + 1
    listed = web_leads.listing(w.session, w.owner)
    assert any("Lan@example.com" in (i["message"] or "") for i in listed["items"])
    assert join("news-key-04", "không phải").status_code == join("news-key-05", "a@b").status_code == 422
    assert join("news-key-06", "bot@example.com", website="x").status_code == 201
    spam = w.session.execute(select(WebLead).where(WebLead.email == "bot@example.com")).scalars().one()
    assert spam.status == "spam"
    web_leads.not_spam(w.session, w.owner, spam.id)
    assert spam.status == "accepted" and _count(w, Customer) == people + 1
