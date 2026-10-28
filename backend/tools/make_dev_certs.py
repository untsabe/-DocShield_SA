"""Create local HTTPS certificates so development traffic is encrypted end to end.

    python tools/make_dev_certs.py

Writes to backend/certs/ (git-ignored):
  dev-ca.pem          local certificate authority (trust this once)
  dev-ca-key.pem      its private key (never share or commit)
  localhost.pem       server certificate for localhost / 127.0.0.1 / ::1
  localhost-key.pem   server private key

The CA has a critical name constraint: it can only vouch for localhost addresses.
Even if its key leaked, it could not be used to impersonate any real website.

To stop browser warnings, trust the CA for your Windows user (no admin needed):
    certutil -user -addstore Root backend\\certs\\dev-ca.pem
"""
from __future__ import annotations

import datetime as dt
import ipaddress
import os
import sys
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

OUT = Path(__file__).resolve().parents[1] / "certs"
HOSTS = ["localhost"]
IPS = ["127.0.0.1", "::1"]


def _write_key(path: Path, key) -> None:
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                       serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def main(force: bool = False) -> None:
    OUT.mkdir(exist_ok=True)
    if (OUT / "localhost.pem").exists() and not force:
        print(f"Certificates already exist in {OUT} (use --force to replace them).")
        return
    now = dt.datetime.now(dt.timezone.utc)
    san = [x509.DNSName(h) for h in HOSTS] + [x509.IPAddress(ipaddress.ip_address(i)) for i in IPS]

    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "VeriGuard local dev CA"),
                         x509.NameAttribute(NameOID.ORGANIZATION_NAME, "VeriGuard (development only)")])
    constraints = x509.NameConstraints(
        permitted_subtrees=[x509.DNSName("localhost"),
                            x509.IPAddress(ipaddress.ip_network("127.0.0.0/8")),
                            x509.IPAddress(ipaddress.ip_network("::1/128"))],
        excluded_subtrees=None)
    ca = (x509.CertificateBuilder()
          .subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
          .serial_number(x509.random_serial_number())
          .not_valid_before(now - dt.timedelta(minutes=5))
          .not_valid_after(now + dt.timedelta(days=825))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                       content_commitment=False, key_encipherment=False,
                                       data_encipherment=False, key_agreement=False,
                                       encipher_only=False, decipher_only=False), critical=True)
          .add_extension(constraints, critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
          .sign(ca_key, hashes.SHA256()))

    key = ec.generate_private_key(ec.SECP256R1())
    cert = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")]))
            .issuer_name(ca_name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=5))
            .not_valid_after(now + dt.timedelta(days=397))  # browsers reject longer server certs
            .add_extension(x509.SubjectAlternativeName(san), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
                           critical=False)
            .sign(ca_key, hashes.SHA256()))

    (OUT / "dev-ca.pem").write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    _write_key(OUT / "dev-ca-key.pem", ca_key)
    (OUT / "localhost.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    _write_key(OUT / "localhost-key.pem", key)
    print(f"Created development certificates in {OUT}")
    print("Trust the local CA once so browsers accept https://localhost:5180 :")
    print(f"    certutil -user -addstore Root \"{OUT / 'dev-ca.pem'}\"")


if __name__ == "__main__":
    main(force="--force" in sys.argv)
