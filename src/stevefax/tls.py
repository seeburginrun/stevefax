"""HTTPS, chosen on /settings: off, your own certificate, a self-signed one, or a reverse proxy.

The choice is kept in ``settings.json`` and takes effect when stevefax next starts. Certificates
live in the ``tls`` folder in the data folder. A certificate that won't load at start-up leaves
stevefax on plain HTTP, so /settings stays reachable to fix it; ``stevefax https-off`` (run in
the container) turns HTTPS off from the server.
"""

import ipaddress
import re
import ssl
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from stevefax import settings

MODES = {
    "off": "Off: plain HTTP",
    "own": "Your own certificate",
    "self": "A self-signed certificate that stevefax makes",
    "proxy": "Behind a reverse proxy that does HTTPS",
}
FILE = re.compile(r"^[\w.-]{1,100}$")
HOST = re.compile(
    r"^(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$"
)
SELF_CERT, SELF_KEY = "self-signed.pem", "self-signed-key.pem"
SELF_DAYS = 825


def loads(cert: Path, key: Path) -> str | None:
    """None when the certificate and key load together; otherwise why not."""
    if not cert.is_file() or not key.is_file():
        return f"stevefax can't find {cert.name} and {key.name} in the tls folder."
    try:
        ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(cert, key)
    except (ssl.SSLError, OSError, ValueError) as e:
        return f"The certificate and key don't load together ({type(e).__name__})."
    return None


def make_self_signed(cert: Path, key: Path, names: list[str]) -> None:
    """An EC certificate for ``names`` (host names or IP addresses), valid for 825 days."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    private = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, names[0])])
    sans: list[x509.GeneralName] = []
    for n in names:
        try:
            sans.append(x509.IPAddress(ipaddress.ip_address(n)))
        except ValueError:
            sans.append(x509.DNSName(n))
    now = datetime.now(UTC)
    built = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(private.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=SELF_DAYS))
        .add_extension(x509.SubjectAlternativeName(sans), critical=False)
        # its own authority, so phones and computers can be told to trust it
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(private, hashes.SHA256())
    )
    cert.parent.mkdir(parents=True, exist_ok=True)
    pem = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    key.write_bytes(pem)
    key.chmod(0o600)
    cert.write_bytes(built.public_bytes(serialization.Encoding.PEM))


class TLS:
    def __init__(self, data: Path) -> None:
        self.file, self.dir = data / "settings.json", data / "tls"

    def saved(self) -> dict[str, Any]:
        h = settings.read(self.file).get("https") or {}
        return {"mode": h.get("mode", "off"), "cert": h.get("cert", "fullchain.pem"),
                "key": h.get("key", "privkey.pem"), "names": h.get("names") or []}  # fmt: skip

    def configure(self, mode: str, cert: str, key: str, names: str) -> str | None:
        """Keep the choice for the next start. An error, or None."""
        if mode not in MODES:
            return "Pick one of the HTTPS choices."
        cert, key = cert.strip() or "fullchain.pem", key.strip() or "privkey.pem"
        if not (FILE.match(cert) and FILE.match(key)):
            return "Give the certificate and key as file names in the tls folder, such as fullchain.pem."
        wanted = [n.lower() for n in re.split(r"[\s,]+", names) if n][:10]
        for n in wanted:
            try:
                ipaddress.ip_address(n)
            except ValueError:
                if not HOST.match(n):
                    return f"{n} isn't a host name or IP address."
        if mode == "own" and (err := loads(self.dir / cert, self.dir / key)):
            return err
        if mode == "self":
            if not wanted:
                return "Give the names or addresses you open stevefax at, such as stevefax.local 192.168.1.20."
            old = self.saved()
            if wanted != old["names"] or loads(self.dir / SELF_CERT, self.dir / SELF_KEY):
                make_self_signed(self.dir / SELF_CERT, self.dir / SELF_KEY, wanted)
        settings.update(self.file, https={"mode": mode, "cert": cert, "key": key, "names": wanted})
        return None

    def files(self) -> tuple[Path, Path] | None:
        """The certificate and key for the saved choice, or None when stevefax serves plain HTTP."""
        s = self.saved()
        if s["mode"] == "own":
            return self.dir / s["cert"], self.dir / s["key"]
        if s["mode"] == "self":
            return self.dir / SELF_CERT, self.dir / SELF_KEY
        return None

    def start(self) -> tuple[str, dict[str, Any], str]:
        """At start-up: the mode actually used, uvicorn's arguments for it, and any error."""
        mode = self.saved()["mode"]
        if mode == "proxy":
            return "proxy", {"proxy_headers": True, "forwarded_allow_ips": "*"}, ""
        if (f := self.files()) is None:
            return "off", {}, ""
        if err := loads(*f):
            return "off", {}, f"HTTPS is set, but stevefax started on plain HTTP: {err}"
        return mode, {"ssl_certfile": str(f[0]), "ssl_keyfile": str(f[1])}, ""

    def turn_off(self) -> None:
        settings.update(self.file, https={**self.saved(), "mode": "off"})
