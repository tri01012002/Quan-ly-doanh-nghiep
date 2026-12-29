"""Write a self-signed certificate (key and certificate in one file) for trying a page over HTTPS on the office network.

    python scripts/self_signed_cert.py storage/https.pem 192.168.1.10 localhost

Browsers show a warning with it, so it is for trials only: a real site uses a domain and a certificate from Let's Encrypt.
The file is kept while it still covers the same addresses and has 30 days left; otherwise it is written again.
"""
import ipaddress
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


def name_of(host: str) -> x509.GeneralName:
    try:
        return x509.IPAddress(ipaddress.ip_address(host))
    except ValueError:
        return x509.DNSName(host)


def still_good(path: Path, names: list[x509.GeneralName]) -> bool:
    try:
        cert = x509.load_pem_x509_certificate(path.read_bytes())
        covered = list(cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value)
    except (OSError, ValueError, x509.ExtensionNotFound):
        return False
    return covered == names and cert.not_valid_after_utc > datetime.now(UTC) + timedelta(days=30)


def write(path: Path, hosts: list[str]) -> bool:
    names = [name_of(h) for h in hosts]
    if still_good(path, names):
        return False
    key, now = ec.generate_private_key(ec.SECP256R1()), datetime.now(UTC)
    who = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hosts[0])])
    cert = (
        x509.CertificateBuilder().subject_name(who).issuer_name(who).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=396))  # phones refuse more than 398 days
        .add_extension(x509.SubjectAlternativeName(names), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(key, hashes.SHA256())
    )
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    new = path.with_suffix(".new")
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        f.write(pem + cert.public_bytes(serialization.Encoding.PEM))
    new.replace(path)
    return True


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    hosts = [h for h in sys.argv[2:] if h]
    print("Certificate written for" if write(Path(sys.argv[1]), hosts) else "Certificate kept for", ", ".join(hosts))
