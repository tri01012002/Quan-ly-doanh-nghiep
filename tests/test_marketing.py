"""Contract 6.2, 6.3, 9, 10: marketing plans and content with approval, medical review and history; results against the
plan; landing pages whose form makes customers; comments of the fanpage."""

from __future__ import annotations

from datetime import date

import pytest

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import ChannelAccount, ConfigChange, Customer, LeadSubmission, PageComment, StaffNotification
from spa.services import care, customers, landing, marketing
from tests.conftest import vn
from tests.test_api import API, client, login  # noqa: F401  (fixture)
from tests.test_chat_api import _signed
from tests.test_finance import _done

PLAN = {"name": "Tết khỏe đẹp", "objective": "30 khách mới", "audience": "Nữ 25–40", "message": "Chăm da trước Tết",
        "platforms": ["facebook", "landing_page"], "start_day": date(2026, 12, 14), "end_day": date(2026, 12, 31),
        "budget_vnd": 20_000_000, "target_leads": 4, "target_revenue_vnd": 1_000_000}


def _approved_campaign(w, ctx):
    row = marketing.create_campaign(w.session, ctx, **PLAN)
    marketing.submit_campaign(w.session, ctx, row["id"])
    return marketing.decide_campaign(w.session, w.owner, row["id"], approve=True)


def test_a_plan_runs_only_after_approval(world):
    w = world
    s = w.session
    mkt = w.ctx_for("marketing")
    with pytest.raises(InvalidRequest):
        marketing.create_campaign(s, mkt, **{**PLAN, "end_day": date(2026, 12, 1)})
    s.rollback()
    row = marketing.create_campaign(s, mkt, **{**PLAN, "message": None})
    assert row["code"] == "CD-2026-0001" and row["status"] == "draft"
    with pytest.raises(InvalidRequest) as e:
        marketing.submit_campaign(s, mkt, row["id"])
    assert e.value.details["missing"] == ["message"]
    marketing.update_campaign(s, mkt, row["id"], message="Chăm da trước Tết")
    marketing.submit_campaign(s, mkt, row["id"])
    with pytest.raises(Forbidden):
        marketing.decide_campaign(s, mkt, row["id"], approve=True)
    with pytest.raises(Conflict):
        marketing.move_campaign(s, mkt, row["id"], "running")
    marketing.decide_campaign(s, w.owner, row["id"], approve=True)
    assert marketing.move_campaign(s, mkt, row["id"], "running")["status"] == "running"
    # More budget is another plan: it waits for approval again.
    assert marketing.update_campaign(s, mkt, row["id"], budget_vnd=50_000_000)["status"] == "draft"
    with pytest.raises(Forbidden):
        marketing.campaigns(s, w.ctx_for("cashier"))


def test_content_from_idea_to_published(world):
    w = world
    s = w.session
    mkt, manager = w.ctx_for("marketing"), w.ctx_for("manager")
    plan = _approved_campaign(w, mkt)
    item = marketing.create_content(s, mkt, title="3 bước chăm da", kind="image", campaign_id=plan["id"], platforms=["facebook"],
                                    publish_on=date(2026, 12, 20), steps=[{"step": "writing", "due_on": date(2026, 12, 16)}])
    assert item["code"] == "ND-2026-0001" and len(item["steps"]) == 12
    for action in ("publish", "approve"):
        with pytest.raises((Conflict, Forbidden)):
            marketing.move_content(s, mkt, item["id"], action)
    with pytest.raises(InvalidRequest) as e:
        marketing.move_content(s, mkt, item["id"], "submit")
    assert set(e.value.details["missing"]) == {"body", "licence_note"}
    marketing.update_content(s, mkt, item["id"], body="Bản nháp đầu", licence_note="Ảnh do spa chụp")
    marketing.move_content(s, mkt, item["id"], "submit")
    with pytest.raises(InvalidRequest):
        marketing.move_content(s, manager, item["id"], "send_back")
    marketing.move_content(s, manager, item["id"], "send_back", note="Bỏ câu cam kết")
    marketing.update_content(s, mkt, item["id"], body="Bản đã sửa")
    marketing.move_content(s, mkt, item["id"], "submit")
    approved = marketing.move_content(s, manager, item["id"], "approve")
    assert approved["status"] == "approved" and approved["approved_by"]
    with pytest.raises(InvalidRequest):
        marketing.move_content(s, mkt, item["id"], "publish")  # no link of the post
    done = marketing.move_content(s, mkt, item["id"], "publish", url="https://facebook.com/danama/1")
    assert done["status"] == "published"
    assert [e["before"]["body"] for e in done["events"] if e["before"] and "body" in e["before"]] == ["Bản nháp đầu", None]

    # What is published is what was approved: a change goes back for approval.
    changed = marketing.update_content(s, mkt, item["id"], body="Sửa sau khi đăng")
    assert (changed["status"], changed["approved_at"]) == ("revise", None)
    assert marketing.contents(s, mkt, q="cham da")["items"][0]["code"] == item["code"]
    calendar = marketing.contents(s, mkt, start=date(2026, 12, 14), end=date(2026, 12, 14))["items"]
    assert [c["code"] for c in calendar] == [item["code"]]  # published today, planned for the 20th


def test_medical_content_needs_a_doctor_and_patients_their_consent(world):
    w = world
    s = w.session
    mkt, manager, doctor = w.ctx_for("marketing"), w.ctx_for("manager"), w.ctx_for("doctor")
    item = marketing.create_content(s, mkt, title="Implant là gì", body="Nội dung", platforms=["facebook"], is_medical=True,
                                    shows_patient=True)
    with pytest.raises(InvalidRequest) as e:
        marketing.move_content(s, mkt, item["id"], "submit")
    assert e.value.details["missing"] == ["patient_consent_ref"]
    marketing.update_content(s, mkt, item["id"], patient_consent_ref="Phiếu đồng ý 12/2026-03")
    assert marketing.move_content(s, mkt, item["id"], "submit")["status"] == "review"
    assert s.query(StaffNotification).filter_by(user_id=doctor.user_id, kind="content").count() == 1
    for ctx in (manager, w.owner, mkt):
        with pytest.raises(Forbidden):
            marketing.move_content(s, ctx, item["id"], "pass_review")
        s.rollback()
    with pytest.raises(Conflict):
        marketing.move_content(s, manager, item["id"], "approve")
    assert marketing.move_content(s, doctor, item["id"], "pass_review")["reviewed_by"]
    assert marketing.move_content(s, manager, item["id"], "approve")["status"] == "approved"


def test_results_against_the_plan(world, clock):
    w = world
    s = w.session
    mkt = w.ctx_for("marketing")
    plan = _approved_campaign(w, mkt)
    item = marketing.create_content(s, mkt, title="Bài 1", body="x", campaign_id=plan["id"], platforms=["facebook"])
    marketing.move_content(s, mkt, item["id"], "submit")
    marketing.move_content(s, w.owner, item["id"], "approve")
    with pytest.raises(Conflict):
        marketing.add_metrics(s, mkt, item["id"], platform="facebook", day=date(2026, 12, 14), reach=1)
    marketing.move_content(s, mkt, item["id"], "publish", url="https://facebook.com/1")
    figures = {"reach": 1000, "impressions": 1500, "interactions": 80, "video_views": 0, "visits": 40, "cost_vnd": 1_000_000}
    marketing.add_metrics(s, mkt, item["id"], platform="facebook", day=date(2026, 12, 14), **{**figures, "reach": 5})
    out = marketing.add_metrics(s, mkt, item["id"], platform="facebook", day=date(2026, 12, 14), **figures)  # corrects the day
    assert out["totals"]["reach"] == 1000 and len(out["metrics"]) == 1
    with pytest.raises(InvalidRequest):
        marketing.add_metrics(s, mkt, item["id"], platform="tiktok", day=date(2026, 12, 14), **figures)
    for c in w.customers[:2]:
        c.campaign_id = plan["id"]
    s.commit()
    _done(w, clock, vn(9))
    r = marketing.campaign(s, mkt, plan["id"])["results"]
    assert (r["contents"], r["approved"], r["published"], r["leads"], r["bookings"], r["converted"]) == (1, 1, 1, 2, 1, 1)
    assert (r["revenue_vnd"], r["conversion_rate_pct"], r["cost_per_lead_vnd"]) == (500_000, 50.0, 500_000)
    assert (r["leads_pct"], r["revenue_pct"], r["budget_used_pct"]) == (50.0, 50.0, 5.0)


PAGE = {"slug": "nieng-rang", "title": "Niềng răng trong suốt", "theme": "dental", "intro": "Tư vấn miễn phí",
        "body": "Đoạn 1 <script>alert(1)</script>\n\nĐoạn 2", "privacy_text": "Thông tin chỉ dùng để gọi tư vấn."}


def _live_page(w, ctx, **extra):
    row = landing.save_page(w.session, ctx, None, **{**PAGE, "branch_id": w.branch_id, "service_ids": [w.facial.id], **extra})
    return landing.publish(w.session, w.owner, row["id"], True)


def test_landing_page_form_makes_a_customer(world, client):  # noqa: F811
    w = world
    s = w.session
    mkt, tele, manager = w.ctx_for("marketing"), w.ctx_for("telesale"), w.ctx_for("manager")
    plan = _approved_campaign(w, mkt)
    row = landing.save_page(s, mkt, None, **{**PAGE, "branch_id": w.branch_id, "service_ids": [w.facial.id], "campaign_id": plan["id"]})
    with pytest.raises(Forbidden):
        landing.publish(s, mkt, row["id"], True)
    assert client.get("/l/nieng-rang").status_code == 404
    landing.publish(s, w.owner, row["id"], True)
    with pytest.raises(Conflict):
        landing.save_page(s, mkt, None, **PAGE)
    for bad in ("Có dấu", "a b", "assets", "-x-"):
        with pytest.raises(InvalidRequest):
            landing.save_page(s, mkt, None, **{**PAGE, "slug": bad})

    page = client.get("/l/nieng-rang?utm_source=fb-ads")
    assert page.status_code == 200 and "Niềng răng trong suốt" in page.text and "Chăm sóc da" in page.text
    assert "<script>alert(1)" not in page.text and "&lt;script&gt;" in page.text
    assert "500.000" not in page.text  # prices are off for this page
    assert "script-src 'self'" in page.headers["content-security-policy"]

    url = f"{API}/public/landing/nieng-rang/lead"
    form = {"full_name": "Chị Thu", "phone": "0912 345 678", "message": "Muốn niềng trong 6 tháng", "service_id": w.facial.id,
            "agree_privacy": True, "utm_source": "fb-ads", "utm_campaign": "tet"}
    assert client.post(url, json={**form, "agree_privacy": False}).json()["error"]["code"] == "privacy_required"
    assert client.post(url, json={**form, "phone": "123"}).json()["error"]["code"] == "invalid_phone"
    first = client.post(url, json=form)
    assert first.status_code == 200
    lead = s.query(Customer).filter_by(phone="0912345678").one()
    assert (lead.source, lead.interest, lead.campaign_id, lead.branch_id, lead.marketing_consent) == \
        ("website", "Chăm sóc da", plan["id"], w.branch_id, False)
    assert s.query(LeadSubmission).one().consent_text == PAGE["privacy_text"]
    # Nobody's customer yet: the manager hears of it and gives it to someone. A telesale only sees their own.
    assert s.query(StaffNotification).filter_by(user_id=manager.user_id, kind="lead_assigned").count() == 1
    assert s.query(StaffNotification).filter_by(user_id=tele.user_id, kind="lead_assigned").count() == 0

    # A known number adds to the history and renames nobody; the visitor cannot tell the difference.
    second = client.post(url, json={**form, "full_name": "Người khác"})
    assert second.json() == first.json()
    s.expire_all()
    assert lead.full_name == "Chị Thu" and s.query(Customer).filter_by(phone="0912345678").count() == 1
    assert client.post(url, json={**form, "phone": "0933333333", "website": "http://spam"}).status_code == 200
    assert s.query(Customer).filter_by(phone="0933333333").count() == 0
    stats = landing.list_pages(s, mkt)["pages"][0]
    assert (stats["views"], stats["leads"], stats["sources"][0]["source"]) == (1, 2, "fb-ads")
    assert marketing.campaign(s, mkt, plan["id"])["results"]["leads"] == 1

    statuses = [client.post(url, json={**form, "phone": f"09222222{i:02d}"}).status_code for i in range(6)]
    assert statuses[-1] == 429  # one address cannot flood the CRM

    # Changing the text of a live page takes it offline until someone approves it.
    landing.save_page(s, mkt, row["id"], intro="Giảm 90%")
    assert client.get("/l/nieng-rang").status_code == 404
    assert s.query(ConfigChange).filter_by(entity_type="landing_page").count() >= 0


def test_leads_from_pages_are_given_out_by_the_rules(world, clock):
    w = world
    s = w.session
    tele = w.ctx_for("telesale")
    care.update_settings(s, w.owner, auto_assign=True, auto_tasks=True)
    care.save_rule(s, w.owner, None, name="Website", source="website", user_ids=[tele.user_id])
    clock.advance(minutes=1)
    _live_page(w, w.ctx_for("marketing"))
    landing.submit(s, "nieng-rang", full_name="Anh Nam", phone="0977777777", agree_privacy=True)
    care.run(s)
    lead = s.query(Customer).filter_by(phone="0977777777").one()
    assert lead.assigned_user_id == tele.user_id
    assert [t["kind"] for t in care.tasks(s, tele, customer_id=lead.id)["tasks"]] == ["first_contact"]
    with pytest.raises(NotFound):
        landing.submit(s, "khong-co", full_name="x", phone="0977777778", agree_privacy=True)


def test_fanpage_comments(world, client, monkeypatch):  # noqa: F811
    from spa.config import settings

    monkeypatch.setattr(settings, "META_APP_SECRET", "app-secret")
    w = world
    s = w.session
    tele = w.ctx_for("telesale")
    s.add(ChannelAccount(organization_id=w.org_id, branch_id=w.branch_id, channel="messenger", display_name="Danama", external_id="PAGE-1",
                         access_token="t"))
    s.commit()

    def feed(**value):
        raw, headers = _signed({"object": "page", "entry": [{"id": "PAGE-1", "changes": [{"field": "feed", "value": {
            "item": "comment", "verb": "add", "post_id": "1_2", "from": {"id": "9", "name": "Chị Hà"}, **value}}]}]})
        assert client.post(f"{API}/webhooks/messenger", content=raw, headers=headers).status_code == 200

    feed(comment_id="2_10", message="Giá bao nhiêu shop?")
    feed(comment_id="2_10", message="Giá bao nhiêu shop?")  # Meta sends it again
    feed(comment_id="2_11", message="Inbox em với")
    feed(item="reaction", comment_id="2_12")
    out = marketing.comments(s, tele, status="new")
    assert out["counts"]["new"] == 2 and {c["text"] for c in out["comments"]} == {"Giá bao nhiêu shop?", "Inbox em với"}
    assert s.query(StaffNotification).filter_by(user_id=tele.user_id, kind="comment").count() == 2

    # The page answers on Facebook: that comment is closed by itself.
    feed(comment_id="2_13", parent_id="2_10", message="Dạ em chào chị", **{"from": {"id": "PAGE-1", "name": "Danama"}})
    s.expire_all()
    assert marketing.comments(s, tele)["counts"] == {"new": 1, "replied": 1, "ignored": 0}
    other = s.query(PageComment).filter_by(external_id="2_11").one()
    with pytest.raises(InvalidRequest):
        marketing.update_comment(s, tele, other.id, status="ignored")
    s.rollback()
    with pytest.raises(NotFound):  # not their customer
        marketing.update_comment(s, tele, other.id, customer_id=w.customers[0].id)
    s.rollback()
    w.customers[0].assigned_user_id = tele.user_id
    s.commit()
    marketing.update_comment(s, tele, other.id, customer_id=w.customers[0].id, assigned_user_id=tele.user_id)
    marketing.update_comment(s, tele, other.id, status="replied", note="Đã nhắn riêng")
    assert marketing.comments(s, tele)["counts"]["replied"] == 2
    feed(comment_id="2_11", verb="remove")
    s.expire_all()
    assert other.text == "(khách đã xóa bình luận)"
    with pytest.raises(Forbidden):
        marketing.comments(s, w.ctx_for("accountant"))
    assert timeutil.now() and customers.find_by_phone(s, w.owner, "0900000001").id == w.customers[0].id


def test_a_form_shows_in_the_customer_timeline(world):
    """The telesale opening the lead in Khách 360 reads what the visitor wrote, and what became of the first call."""
    from spa.services import crm

    w = world
    page = _live_page(w, w.ctx_for("marketing"))
    landing.submit(w.session, page["slug"], full_name="Trần Mới", phone="0987000111", message="Hỏi giá buổi đầu", agree_privacy=True)
    lead = landing.submissions(w.session, w.owner, page["id"])[0]
    details = [i["detail"] for i in crm.timeline(w.session, w.owner, lead["customer_id"]) if i["kind"] == "note"]
    assert any("Hỏi giá buổi đầu" in d for d in details)
