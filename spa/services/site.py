"""The spa's public web page: branches, services and prices from the system, approved content in the visitor's language,
and the contact form that goes straight into the CRM (test sheet Điều 6, 7). Rendered here, so it always shows what
the spa has now; only content approved and published for that language ever appears."""

from __future__ import annotations

import html
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa.errors import NotFound
from spa.models import Branch, ChannelAccount, SiteArticle, InvoiceSetting, Organization, Service
from spa.models.catalog import CATEGORY_LABELS
from spa.services import companies, hours, site_articles

POLICY_CHANNEL = "Chính sách"
DEFAULT_POLICY = """Khi bạn gửi form trên trang này, {name} lưu họ tên, số điện thoại, email, quốc gia, dịch vụ quan tâm và nội dung bạn nhập.
Thông tin được dùng để liên hệ tư vấn và đặt lịch cho bạn. Tin ưu đãi chỉ gửi khi bạn đã chọn nhận, và bạn có thể ngừng nhận bất cứ lúc nào.
Chỉ nhân viên được phân quyền của {name} xem được thông tin này.
Để xem, sửa hoặc yêu cầu ngừng sử dụng thông tin của mình, vui lòng liên hệ cơ sở gần nhất.
Bản này do hệ thống tạo sẵn, chưa thay thế chính sách chính thức do {name} ban hành."""
DEFAULT_POLICY_EN = """When you send a form on this page, {name} stores your full name, phone number, email, country, the service you are interested in and what you write.
The information is used to contact you, advise you and book your visit. Offers are sent only if you chose to receive them, and you can stop them at any time.
Only authorised staff of {name} can see this information.
To see or correct your information, or to ask us to stop using it, please contact the clinic.
This text was prepared by the system and does not replace the official policy issued by {name}."""
POLICY_ABROAD = {  # the clinics' own websites also have these editions
    "ko": ("개인정보 처리방침", """이 페이지에서 양식을 보내시면 {name}은(는) 성함, 전화번호, 이메일, 국가, 관심 있는 진료 항목과 작성하신 내용을 저장합니다.
이 정보는 상담 연락과 예약을 위해 사용됩니다. 혜택 소식은 수신에 동의하신 경우에만 보내 드리며, 언제든지 수신을 중단하실 수 있습니다.
{name}의 권한이 있는 직원만 이 정보를 볼 수 있습니다.
본인 정보를 열람·수정하거나 이용 중단을 요청하시려면 병원으로 연락해 주세요.
이 안내문은 시스템이 작성한 것으로, {name}이(가) 발표하는 공식 방침을 대신하지 않습니다."""),
    "zh": ("隐私政策", """您在本页面提交表单后，{name} 会保存您的姓名、电话号码、电子邮箱、国家、感兴趣的项目以及您填写的内容。
这些信息用于与您联系、提供咨询和安排预约。只有在您选择接收时，我们才会发送优惠信息，您可以随时停止接收。
只有 {name} 的授权员工可以查看这些信息。
如需查看、更正您的信息，或要求停止使用，请联系诊所。
本文由系统生成，不能代替 {name} 发布的正式政策。"""),
    "ja": ("プライバシーポリシー", """このページのフォームを送信されると、{name} はお名前、電話番号、メールアドレス、国、ご希望の診療内容およびご入力内容を保存します。
これらの情報は、ご相談のご連絡とご予約のために使用します。お得な情報は、受信を希望された方にのみお送りし、いつでも停止できます。
この情報を閲覧できるのは、{name} の権限を持つスタッフのみです。
ご自身の情報の確認・訂正、または利用停止をご希望の場合は、クリニックまでご連絡ください。
この文章はシステムが作成したもので、{name} が定める正式なポリシーに代わるものではありません。"""),
    "ru": ("Политика конфиденциальности", """Когда вы отправляете форму на этой странице, {name} сохраняет ваше имя, номер телефона, email, страну, интересующую услугу и текст вашего сообщения.
Эти данные нужны, чтобы связаться с вами, проконсультировать и записать на приём. Рассылка об акциях приходит, только если вы на неё согласились; отказаться от неё можно в любое время.
Эти данные видят только уполномоченные сотрудники {name}.
Чтобы посмотреть или исправить свои данные либо попросить прекратить их использование, свяжитесь с клиникой.
Этот текст подготовлен системой и не заменяет официальную политику {name}."""),
}
LANGUAGE_NAMES = {"vi": "Tiếng Việt", "en": "English", "ko": "한국어", "ja": "日本語", "zh": "中文"}
COUNTRIES = [("VN", "Việt Nam (+84)"), ("US", "United States (+1)"), ("KR", "대한민국 (+82)"), ("JP", "日本 (+81)"),
             ("CN", "中国 (+86)"), ("TW", "台灣 (+886)"), ("HK", "香港 (+852)"), ("AU", "Australia (+61)"), ("GB", "United Kingdom (+44)"),
             ("FR", "France (+33)"), ("DE", "Deutschland (+49)"), ("CA", "Canada (+1)"), ("SG", "Singapore (+65)"),
             ("TH", "Thailand (+66)"), ("MY", "Malaysia (+60)"), ("RU", "Россия (+7)"), ("IN", "India (+91)")]
T = {
    "vi": {"services": "Dịch vụ", "about": "Thông tin", "branches": "Cơ sở", "contact": "Đăng ký tư vấn", "name": "Họ và tên",
           "phone": "Số điện thoại", "email": "Email (không bắt buộc)", "country": "Quốc gia", "interest": "Dịch vụ quan tâm",
           "branch": "Cơ sở muốn đến", "any": "Chưa chọn", "message": "Bạn cần hỗ trợ gì?", "send": "Gửi", "sending": "Đang gửi…",
           "consent": "Tôi đồng ý để cơ sở lưu thông tin này để liên hệ tư vấn.",
           "marketing": "Tôi muốn nhận tin ưu đãi (có thể ngừng bất cứ lúc nào).", "minutes": "phút",
           "ok": "Đã nhận thông tin. Nhân viên sẽ liên hệ với bạn.", "required": "Vui lòng điền mục này", "invalid": "Thông tin chưa đúng",
           "failed": "Chưa gửi được, thông tin vẫn còn trên trang. Vui lòng thử lại.", "busy": "Bạn đã gửi nhiều lần, vui lòng chờ ít phút.",
           "price_note": "Giá có thể thay đổi theo tình trạng thực tế sau khi thăm khám."},
    "en": {"services": "Services", "about": "Information", "branches": "Locations", "contact": "Request a consultation", "name": "Full name",
           "phone": "Phone number", "email": "Email (optional)", "country": "Country", "interest": "Service of interest",
           "branch": "Preferred location", "any": "No preference", "message": "How can we help?", "send": "Send", "sending": "Sending…",
           "consent": "I agree that this information is stored so the clinic can contact me.",
           "marketing": "Send me offers (I can stop at any time).", "minutes": "min",
           "ok": "Thank you. Our staff will contact you.", "required": "Please fill this in", "invalid": "This does not look right",
           "failed": "Not sent. What you typed is still here, please try again.", "busy": "Too many forms sent, please wait a few minutes.",
           "price_note": "Prices may change after an examination."},
    "ko": {"services": "서비스", "about": "안내", "branches": "지점", "contact": "상담 신청", "name": "이름", "phone": "전화번호",
           "email": "이메일 (선택)", "country": "국가", "interest": "관심 서비스", "branch": "희망 지점", "any": "선택 안 함",
           "message": "문의 내용", "send": "보내기", "sending": "전송 중…", "consent": "상담 연락을 위해 정보를 저장하는 데 동의합니다.",
           "marketing": "할인 소식을 받겠습니다 (언제든 중단 가능).", "minutes": "분", "ok": "접수되었습니다. 직원이 연락드리겠습니다.",
           "required": "필수 항목입니다", "invalid": "올바르지 않습니다", "failed": "전송되지 않았습니다. 다시 시도해 주세요.",
           "busy": "잠시 후 다시 시도해 주세요.", "price_note": "진료 후 가격이 달라질 수 있습니다."},
    "ja": {"services": "サービス", "about": "ご案内", "branches": "店舗", "contact": "相談を申し込む", "name": "お名前", "phone": "電話番号",
           "email": "メール（任意）", "country": "国", "interest": "ご希望のサービス", "branch": "ご希望の店舗", "any": "指定なし",
           "message": "ご相談内容", "send": "送信", "sending": "送信中…", "consent": "ご連絡のため、この情報の保存に同意します。",
           "marketing": "お得な情報を受け取る（いつでも停止可）。", "minutes": "分", "ok": "受け付けました。スタッフよりご連絡します。",
           "required": "入力してください", "invalid": "正しくありません", "failed": "送信できませんでした。もう一度お試しください。",
           "busy": "しばらくしてからお試しください。", "price_note": "診察後に料金が変わる場合があります。"},
    "zh": {"services": "服务", "about": "资讯", "branches": "门店", "contact": "预约咨询", "name": "姓名", "phone": "电话号码",
           "email": "邮箱（选填）", "country": "国家/地区", "interest": "感兴趣的服务", "branch": "希望前往的门店", "any": "不限",
           "message": "您需要什么帮助？", "send": "提交", "sending": "提交中…", "consent": "我同意保存以上信息以便联系我。",
           "marketing": "我愿意接收优惠信息（可随时取消）。", "minutes": "分钟", "ok": "已收到，工作人员将与您联系。",
           "required": "请填写此项", "invalid": "信息不正确", "failed": "未能提交，请重试。", "busy": "提交过于频繁，请稍后再试。",
           "price_note": "价格可能因检查结果而调整。"},
}


FOOTER = {"vi": ("Chính sách dữ liệu cá nhân", "Mã số thuế"), "en": ("Privacy policy", "Tax code"), "ko": ("개인정보 처리방침", "세금 코드"),
          "ja": ("プライバシーポリシー", "税コード"), "zh": ("隐私政策", "税号")}


def _footer(session: Session, org: Organization, lang: str) -> str:
    """Who runs the site, as registered (Hóa đơn & thuế), and the policy page."""
    e = html.escape
    policy, tax = FOOTER[lang]
    seller = session.execute(select(InvoiceSetting).where(InvoiceSetting.organization_id == org.id)).scalar_one_or_none()
    who = f"<p>{e(seller.legal_name)}<br>{tax}: {e(seller.tax_code)}<br>{e(seller.address)}</p>" if seller else f"<p>{e(org.name)}</p>"
    return f"<footer>{who}<p><a href='/site/{org.id}/policy?lang={lang}'>{e(policy)}</a></p></footer>"


def _chat(session: Session, organization_id: str, prefix: str) -> str:
    """The web chat of Cấu hình > Kênh chat, when there is one."""
    key = session.execute(select(ChannelAccount.external_id).where(
        ChannelAccount.organization_id == organization_id, ChannelAccount.channel == "webchat",
        ChannelAccount.is_active.is_(True)).order_by(ChannelAccount.created_at)).scalars().first()
    return f'<script src="{html.escape(prefix)}/public/webchat/widget.js" data-widget="{html.escape(key)}" async></script>' if key else ""


def policy(session: Session, org: Organization, lang: str, name: str, *, abroad: bool = False) -> tuple[str, str]:
    """Title and text of the policy approved in Marketing > Nội dung (channel "Chính sách"). Without one, only what the system
    really does with the form's data: a wording for the law is the spa's lawyer's to write, not this program's."""
    item = next((c for wanted in (lang, "vi") for c in session.execute(select(SiteArticle).where(
        SiteArticle.organization_id == org.id, SiteArticle.language == wanted, SiteArticle.published_version.is_not(None),
        SiteArticle.channel == POLICY_CHANNEL).order_by(SiteArticle.published_at.desc())).scalars()), None)
    if item:
        return item.published_title, item.published_body
    if lang in POLICY_ABROAD and abroad:
        title, text = POLICY_ABROAD[lang]
        return title, text.format(name=name)
    wanted = lang if lang == "en" else "vi"
    return FOOTER[wanted][0], {"vi": DEFAULT_POLICY, "en": DEFAULT_POLICY_EN}[wanted].format(name=name)


def render_policy(session: Session, organization_id: str, language: str) -> str:
    org = session.get(Organization, organization_id)
    if org is None or org.status != "active":
        raise NotFound("Unknown site")
    lang = language if language in T else "vi"
    e = html.escape
    title, body = policy(session, org, lang, org.name)
    text = "".join(f"<p>{e(p)}</p>" for p in body.split("\n") if p.strip())
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} · {e(org.name)}</title><link rel="stylesheet" href="/site/assets/site.css"></head><body>
<header><strong>{e(org.name)}</strong><nav><a href="/site/{org.id}?lang={lang}">{e(T[lang]['contact'])}</a></nav></header>
<main><h1>{e(title)}</h1>{text}</main>{_footer(session, org, lang)}</body></html>"""


def render(session: Session, organization_id: str, language: str, prefix: str) -> str:
    org = session.get(Organization, organization_id)
    if org is None or org.status != "active":
        raise NotFound("Unknown site")
    lang = language if language in T else "vi"
    t, e = T[lang], html.escape
    branches = session.execute(select(Branch).where(Branch.organization_id == org.id, Branch.is_active.is_(True))
                               .order_by(Branch.name)).scalars().all()
    services = session.execute(select(Service).where(Service.organization_id == org.id, Service.is_active.is_(True))
                               .order_by(Service.category, Service.name)).scalars().all()
    groups: dict[str, list[Service]] = {}
    for s in services:
        groups.setdefault(s.category, []).append(s)
    service_html = "".join(
        f"<section class='group'><h3>{e(CATEGORY_LABELS.get(c, c)) if lang == 'vi' else ''}</h3><ul>" + "".join(
            f"<li><span class='s'>{e(s.name)}{f'<small>{e(s.description)}</small>' if s.description and lang == 'vi' else ''}</span>"
            f"<span class='p'>{'' if s.price_varies else f'{s.price_vnd:,}'.replace(',', '.') + ' ₫'}<small>{s.duration_minutes} {t['minutes']}</small></span></li>"
            for s in items) + "</ul></section>" for c, items in groups.items())
    articles = "".join(
        f"<article id='{e(a.code)}'><h3>{e(a.published_title or '')}</h3>" + "".join(
            f"<p>{e(p)}</p>" for p in (a.published_body or "").split("\n") if p.strip()) + "</article>"
        for a in site_articles.published(session, org.id, lang))
    brands = companies.brands(session, org.id)
    branch_html = "".join(
        f"<li><b>{e(brands[b.id] + ' · ' if brands.get(b.id, b.name) != b.name else '')}{e(b.name)}</b>{f'<span>{e(b.address)}</span>' if b.address else ''}"
        f"{f'<a href=tel:{e(b.phone.replace(chr(32), str()))}>{e(b.phone)}</a>' if b.phone else ''}"
        f"{f'<span>{e(hours.describe(b))}</span>' if b.opening_hours and lang == 'vi' else ''}</li>" for b in branches)
    links = "".join(f"<a href='?lang={k}' lang='{k}'{' aria-current=true' if k == lang else ''}>{v}</a>" for k, v in LANGUAGE_NAMES.items())
    options = "".join(f"<option value='{b.id}'>{e(b.name)}</option>" for b in branches)
    interests = "".join(f"<option>{e(s.name)}</option>" for s in services)
    default_country = {"ko": "KR", "ja": "JP", "zh": "CN", "en": "US"}.get(lang, "VN")
    countries = "".join(f"<option value='{k}'{' selected' if k == default_country else ''}>{e(v)}</option>" for k, v in COUNTRIES)

    def field(name: str, label: str, control: str) -> str:
        return f"<label for='{name}'>{e(label)}</label>{control}<p class='err' id='{name}-err' role='alert'></p>"

    words = e(json.dumps({k: t[k] for k in ("ok", "required", "invalid", "failed", "busy", "send", "sending")}, ensure_ascii=False))
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(org.name)}</title>
<meta name="description" content="{e(org.name)}: {e(', '.join(s.name for s in services[:6]))}">
<link rel="stylesheet" href="/site/assets/site.css"></head><body>
<header><strong>{e(org.name)}</strong><nav aria-label="Language">{links}</nav></header>
<main>
<section id="contact"><h1>{e(t['contact'])}</h1>
<form id="lead" novalidate data-url="{e(prefix)}/public/leads/{org.id}" data-lang="{lang}" data-words="{words}">
{field('full_name', t['name'], "<input id='full_name' name='full_name' autocomplete='name' maxlength='200'>")}
<div class="two"><div>{field('country', t['country'], f"<select id='country' name='country'>{countries}</select>")}</div>
<div>{field('phone', t['phone'], "<input id='phone' name='phone' type='tel' autocomplete='tel' maxlength='32'>")}</div></div>
{field('email', t['email'], "<input id='email' name='email' type='email' autocomplete='email' maxlength='254'>")}
<div class="two"><div>{field('interest', t['interest'], f"<select id='interest' name='interest'><option value=''>{e(t['any'])}</option>{interests}</select>")}</div>
<div>{field('branch_id', t['branch'], f"<select id='branch_id' name='branch_id'><option value=''>{e(t['any'])}</option>{options}</select>")}</div></div>
{field('message', t['message'], "<textarea id='message' name='message' rows='3' maxlength='2000'></textarea>")}
<div class="hp" aria-hidden="true"><label for="website">Website</label><input id="website" name="website" tabindex="-1" autocomplete="off"></div>
<label class="check"><input type="checkbox" id="consent" name="consent"> <span>{e(t['consent'])}</span></label><p class="err" id="consent-err" role="alert"></p>
<label class="check"><input type="checkbox" name="marketing_consent"> <span>{e(t['marketing'])}</span></label>
<button type="submit">{e(t['send'])}</button><p id="result" role="status"></p></form></section>
{f"<section><h2>{e(t['about'])}</h2>{articles}</section>" if articles else ""}
<section><h2>{e(t['services'])}</h2>{service_html}<p class="note">{e(t['price_note'])}</p></section>
<section><h2>{e(t['branches'])}</h2><ul class="branches">{branch_html}</ul></section>
</main>{_footer(session, org, lang)}<script src="/site/assets/site.js"></script>{_chat(session, org.id, prefix)}</body></html>"""
