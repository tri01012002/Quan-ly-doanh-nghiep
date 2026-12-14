"""The invoice as XML in the tax authority's layout (HDon / DLHDon / DSCKS, Quyết định 1450/QĐ-TCT and its
updates), signed with the company's certificate (XML-DSig, RSA-SHA256), with no outside service and no extra
library: the document is written directly in canonical form (C14N 1.0: no XML declaration, attributes in
order, ``<a></a>`` for empty elements, only ``& < >`` escaped in text), so the bytes we digest are the bytes we
store. ``verify`` re-checks a document we produced.

Before connecting a transmission service (T-VAN), compare ``XML_VERSION`` and the element list with the
specification it publishes: the tax authority revises the layout from time to time.
"""

from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

XML_VERSION = "2.1.0"
DSIG = "http://www.w3.org/2000/09/xmldsig#"
C14N = "http://www.w3.org/TR/2001/REC-xml-c14n-20010315"
RSA_SHA256 = "http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"
SHA256 = "http://www.w3.org/2001/04/xmlenc#sha256"
SIGNATURE_PROPERTIES = "http://uri.etsi.org/01903#SignatureProperties"
TAX_RATE_TEXT = {"KCT": "KCT", "KKKNT": "KKKNT", "0": "0%", "5": "5%", "8": "8%", "10": "10%"}


class CertificateError(ValueError):
    """The certificate file, its password or its key cannot be used to sign."""


# ------------------------------------------------------------------ canonical XML


def _text(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\r", "&#xD;")


def _attr(value: str) -> str:
    return (value.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")
            .replace("\t", "&#x9;").replace("\n", "&#xA;").replace("\r", "&#xD;"))


@dataclass
class El:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    children: list[El] = field(default_factory=list)
    text: str | None = None

    def add(self, tag: str, text=None, **attrs) -> El:
        child = El(tag, {k: str(v) for k, v in attrs.items()}, [], None if text is None else str(text))
        self.children.append(child)
        return child

    def opt(self, tag: str, text) -> None:
        """Add only when there is a value: optional elements are left out, not sent empty."""
        if text not in (None, ""):
            self.add(tag, text)

    def c14n(self, namespace: str | None = None) -> str:
        """Canonical form. ``namespace``: the default namespace in scope, written on this element (as C14N
        does for the top of a subset) and left implicit below."""
        attrs = dict(sorted(self.attrs.items()))
        head = f' xmlns="{namespace}"' if namespace else ""
        body = "".join(f' {k}="{_attr(v)}"' for k, v in attrs.items())
        inner = _text(self.text or "") + "".join(c.c14n() for c in self.children)
        return f"<{self.tag}{head}{body}>{inner}</{self.tag}>"


# ------------------------------------------------------------------ certificate


@dataclass
class Signer:
    key: rsa.RSAPrivateKey
    certificate: x509.Certificate

    @property
    def subject(self) -> str:
        return self.certificate.subject.rfc4514_string()

    @property
    def issuer(self) -> str:
        return self.certificate.issuer.rfc4514_string()

    @property
    def serial(self) -> str:
        return format(self.certificate.serial_number, "X")

    @property
    def not_after(self) -> datetime:
        return self.certificate.not_valid_after_utc

    @property
    def not_before(self) -> datetime:
        return self.certificate.not_valid_before_utc

    def tax_codes(self) -> set[str]:
        """Vietnamese CAs put the tax code in the subject as "MST:0101234567" (often in UID or CN)."""
        return set(re.findall(r"MST:?\s*([0-9]{10}(?:-[0-9]{3})?)", self.subject))

    def sign(self, data: bytes) -> bytes:
        return self.key.sign(data, padding.PKCS1v15(), hashes.SHA256())


def load_signer(p12_base64: str, password: str | None) -> Signer:
    try:
        key, cert, _ = pkcs12.load_key_and_certificates(base64.b64decode(p12_base64),
                                                        password.encode() if password else None)
    except Exception as exc:  # wrong password or not a PKCS#12 file
        raise CertificateError("Cannot open the certificate file with this password") from exc
    if key is None or cert is None:
        raise CertificateError("The file holds no private key and certificate")
    if not isinstance(key, rsa.RSAPrivateKey):
        raise CertificateError("Only RSA keys are supported")
    return Signer(key, cert)


def test_certificate(tax_code: str, name: str, password: str) -> str:
    """A self-signed certificate for trying the system: invoices signed with it have no legal value."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, name[:64]),
        x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "CHUNG THU THU - KHONG CO GIA TRI PHAP LY"),
        x509.NameAttribute(NameOID.USER_ID, f"MST:{tax_code}"),
        x509.NameAttribute(NameOID.COUNTRY_NAME, "VN"),
    ])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=365)).sign(key, hashes.SHA256()))
    data = pkcs12.serialize_key_and_certificates(b"test", key, cert, None,
                                                serialization.BestAvailableEncryption(password.encode()))
    return base64.b64encode(data).decode()


# ------------------------------------------------------------------ building


def _money(n: int) -> str:
    return str(int(n))


def build(inv: dict) -> El:
    """``inv``: the invoice as ``invoices._xml_input`` prepares it (seller, buyer, lines, totals)."""
    root = El("HDon")
    data = root.add("DLHDon", Id="data")
    general = data.add("TTChung")
    general.add("PBan", XML_VERSION)
    general.add("THDon", "HÓA ĐƠN GIÁ TRỊ GIA TĂNG")
    general.add("KHMSHDon", inv["template"])
    general.add("KHHDon", inv["symbol"])
    general.add("SHDon", inv["number"])
    general.add("NLap", inv["issue_day"])
    general.add("DVTTe", "VND")
    general.add("TGia", "1")
    general.add("HTTToan", inv["payment_method"])
    if inv.get("related"):
        rel = inv["related"]
        linked = general.add("TTHDLQuan")
        linked.add("TCHDon", "1" if inv["kind"] == "replacement" else "2")
        linked.add("LHDCLQuan", "1")
        linked.add("KHMSHDCLQuan", rel["template"])
        linked.add("KHHDCLQuan", rel["symbol"])
        linked.add("SHDCLQuan", rel["number"])
        linked.add("NLHDCLQuan", rel["issue_day"])
        linked.opt("GChu", inv.get("correction_reason"))

    content = data.add("NDHDon")
    seller = content.add("NBan")
    s = inv["seller"]
    seller.add("Ten", s["legal_name"])
    seller.add("MST", s["tax_code"])
    seller.add("DChi", s["address"])
    seller.opt("SDThoai", s.get("phone"))
    seller.opt("DCTDTu", s.get("email"))
    seller.opt("STKNHang", s.get("bank_account"))
    seller.opt("TNHang", s.get("bank_name"))
    buyer = content.add("NMua")
    b = inv["buyer"]
    buyer.opt("Ten", b.get("company"))
    buyer.opt("MST", b.get("tax_code"))
    buyer.opt("DChi", b.get("address"))
    buyer.opt("MKHang", b.get("customer_code"))
    buyer.opt("SDThoai", b.get("phone"))
    buyer.opt("DCTDTu", b.get("email"))
    buyer.opt("HVTNMHang", b.get("name"))
    buyer.opt("CCCDan", b.get("id_number"))

    goods = content.add("DSHHDVu")
    for line in inv["lines"]:
        item = goods.add("HHDVu")
        item.add("TChat", "1")
        item.add("STT", line["position"])
        item.opt("MHHDVu", line.get("code"))
        item.add("THHDVu", line["name"])
        item.add("DVTinh", line["unit"])
        item.add("SLuong", line["quantity"])
        item.add("DGia", _money(line["unit_price_vnd"]))
        if line["discount_vnd"]:
            item.add("STCKhau", _money(line["discount_vnd"]))
        item.add("ThTien", _money(line["net_vnd"]))
        item.add("TSuat", TAX_RATE_TEXT[line["vat_rate"]])

    pay = content.add("TToan")
    by_rate = pay.add("THTTLTSuat")
    for rate, figures in inv["by_rate"].items():
        row = by_rate.add("LTSuat")
        row.add("TSuat", TAX_RATE_TEXT[rate])
        row.add("ThTien", _money(figures["net_vnd"]))
        row.add("TThue", _money(figures["tax_vnd"]))
    pay.add("TgTCThue", _money(inv["subtotal_vnd"]))
    pay.add("TgTThue", _money(inv["vat_vnd"]))
    pay.add("TTCKTMai", "0")
    pay.add("TgTTTBSo", _money(inv["total_vnd"]))
    pay.add("TgTTTBChu", inv["total_in_words"])
    root.add("DSCKS").add("NBan")
    return root


def _digest(text: str) -> str:
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


def _reference(parent: El, uri: str, digest: str) -> None:
    ref = parent.add("Reference", URI=uri)
    ref.add("Transforms").add("Transform", Algorithm=C14N)
    ref.add("DigestMethod", Algorithm=SHA256)
    ref.add("DigestValue", digest)


def sign(root: El, signer: Signer, signing_time: datetime) -> str:
    """Sign DLHDon (and the signing time) into DSCKS/NBan; returns the whole document."""
    data = root.children[0]
    holder = root.children[1].children[0]
    signature = El("Signature", {"Id": "seller"})

    obj = El("Object", {"Id": "SigningTime"})
    prop = obj.add("SignatureProperties").add("SignatureProperty", Target="#seller")
    prop.add("SigningTime", signing_time.astimezone(timezone(timedelta(hours=7))).strftime("%Y-%m-%dT%H:%M:%S"))

    info = El("SignedInfo")
    info.add("CanonicalizationMethod", Algorithm=C14N)
    info.add("SignatureMethod", Algorithm=RSA_SHA256)
    _reference(info, "#data", _digest(data.c14n()))
    _reference(info, "#SigningTime", _digest(obj.c14n(DSIG)))

    value = base64.b64encode(signer.sign(info.c14n(DSIG).encode())).decode()
    signature.children.append(info)
    signature.add("SignatureValue", value)
    key_info = signature.add("KeyInfo").add("X509Data")
    key_info.add("X509SubjectName", signer.subject)
    key_info.add("X509Certificate", base64.b64encode(
        signer.certificate.public_bytes(serialization.Encoding.DER)).decode())
    signature.children.append(obj)
    holder.children.append(signature)
    return root.c14n().replace('<Signature Id="seller">', f'<Signature xmlns="{DSIG}" Id="seller">', 1)


def unsigned(root: El) -> str:
    return root.c14n()


# ------------------------------------------------------------------ checking


def _part(document: str, tag: str) -> str:
    match = re.search(rf"<{tag}[ >].*?</{tag}>", document, re.S)
    if not match:
        raise ValueError(f"No {tag} in the document")
    return match.group(0)


def _with_namespace(fragment: str, tag: str) -> str:
    return fragment.replace(f"<{tag}", f'<{tag} xmlns="{DSIG}"', 1)


def verify(document: str) -> dict:
    """Check a document signed by ``sign``: both digests and the signature against the embedded
    certificate. Uses the standard library's canonicalizer as an independent check of our serialization."""
    ElementTree.fromstring(document)  # well formed
    data = _part(document, "DLHDon")
    obj = _with_namespace(_part(document, "Object"), "Object")
    info = _with_namespace(_part(document, "SignedInfo"), "SignedInfo")
    digests = re.findall(r"<DigestValue>(.*?)</DigestValue>", info)
    ok_data = digests[0] == _digest(ElementTree.canonicalize(data))
    ok_time = digests[1] == _digest(ElementTree.canonicalize(obj))
    cert = x509.load_der_x509_certificate(base64.b64decode(re.search(
        r"<X509Certificate>(.*?)</X509Certificate>", document, re.S).group(1)))
    value = base64.b64decode(re.search(r"<SignatureValue>(.*?)</SignatureValue>", document, re.S).group(1))
    try:
        cert.public_key().verify(value, ElementTree.canonicalize(info).encode(), padding.PKCS1v15(), hashes.SHA256())
        ok_signature = True
    except Exception:
        ok_signature = False
    return {"data_digest": ok_data, "time_digest": ok_time, "signature": ok_signature,
            "valid": ok_data and ok_time and ok_signature, "subject": cert.subject.rfc4514_string()}
