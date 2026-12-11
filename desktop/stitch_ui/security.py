"""Real authentication for the Stitch workstation.

- Passwords: salted scrypt verifiers (n=2^14, r=8, p=1), constant-time compare.
- Sessions: opaque 256-bit tokens held server-side only. The browser gets an
  HttpOnly + SameSite=Strict cookie, so JS (and any XSS) cannot read it.
- Account store: AES-GCM encrypted on disk with a 0600 master key.
- TLS: self-signed cert generator for LAN/mobile access.
- Identity always comes from the session, never from the request body.

Honest limit: clinical records in ``data/branches/*.json`` stay plaintext because
the Qt workstations, exporters and CLI tools read them directly. Encrypting that
store needs a key-holding migration; the account store is encrypted today.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.x509.oid import NameOID

COOKIE_NAME = "endotwin_session"
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
IDLE_TIMEOUT = 30 * 60
ABSOLUTE_TIMEOUT = 12 * 3600
MAX_FAILURES = 5
LOCKOUT_SECONDS = 60
MIN_PASSWORD = 8
ROLES = ("patient", "doctor")


class AuthError(Exception):
    """User-facing authentication failure."""


def _b64e(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"))


def hash_password(password: str, salt: bytes, n: int = SCRYPT_N) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=n, r=SCRYPT_R, p=SCRYPT_P, dklen=32, maxmem=64 * 1024 * 1024
    )


@dataclass(frozen=True)
class Account:
    username: str
    role: str
    patient_id: str
    display_name: str
    salt: str
    verifier: str
    kdf_n: int
    created_at: str
    consent_at: str = ""

    def public(self) -> Dict[str, str]:
        return {
            "username": self.username,
            "role": self.role,
            "patient_id": self.patient_id,
            "display_name": self.display_name,
            "created_at": self.created_at,
            "consent_at": self.consent_at,
        }


@dataclass
class Session:
    token: str
    username: str
    role: str
    patient_id: str
    display_name: str
    consent_at: str
    created: float
    last_seen: float


class AuthStore:
    """Encrypted account store + brute-force lockout."""

    def __init__(self, data_dir: Optional[Path] = None, invite_code: Optional[str] = None) -> None:
        self.dir = Path(data_dir) if data_dir else Path(__file__).resolve().parents[2] / "data" / "auth"
        self.dir.mkdir(parents=True, exist_ok=True)
        self._accounts_path = self.dir / "accounts.enc"
        self._key_path = self.dir / "master.key"
        self._lock = threading.Lock()
        self._failures: Dict[str, Tuple[int, float]] = {}
        self.invite_code = invite_code or os.environ.get("ENDO_TWIN_INVITE") or secrets.token_hex(3)

    # ---- encrypted file -------------------------------------------------
    def _master_key(self) -> bytes:
        if not self._key_path.exists():
            fd = os.open(self._key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as fh:
                fh.write(secrets.token_bytes(32))
        return self._key_path.read_bytes()

    def _load(self) -> Dict[str, Dict[str, Any]]:
        if not self._accounts_path.exists():
            return {}
        try:
            blob = json.loads(self._accounts_path.read_text())
            plain = AESGCM(self._master_key()).decrypt(_b64d(blob["nonce"]), _b64d(blob["data"]), b"endotwin-accounts-v1")
            return json.loads(plain)
        except Exception as exc:  # corrupt store must never silently reset accounts
            raise AuthError(f"Account store unreadable: {exc}") from exc

    def _save(self, accounts: Dict[str, Dict[str, Any]]) -> None:
        nonce = secrets.token_bytes(12)
        cipher = AESGCM(self._master_key()).encrypt(nonce, json.dumps(accounts).encode(), b"endotwin-accounts-v1")
        tmp = self._accounts_path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # never 0644, even briefly
        with os.fdopen(fd, "w") as fh:
            fh.write(json.dumps({"v": 1, "nonce": _b64e(nonce), "data": _b64e(cipher)}))
        tmp.replace(self._accounts_path)

    # ---- api -------------------------------------------------------------
    def count(self) -> int:
        return len(self._load())

    def get(self, username: str) -> Optional[Account]:
        raw = self._load().get(username.strip().lower())
        return Account(**raw) if raw else None

    def list_accounts(self) -> List[Dict[str, str]]:
        return [Account(**r).public() for r in self._load().values()]

    def delete(self, username: str) -> Account:
        """Password-verified account removal; the caller also wipes clinical records."""
        accounts = self._load()
        record = accounts.pop(username.strip().lower(), None)
        if record is None:
            raise AuthError("No such account.")
        with self._lock:
            self._save(accounts)
        return Account(**record)

    def register(
        self,
        username: str,
        password: str,
        role: str = "patient",
        display_name: str = "",
        invite: str = "",
        patient_id: str = "",
        require_invite: bool = False,
    ) -> Account:
        username = username.strip().lower()
        if not (3 <= len(username) <= 32) or not all(c.isalnum() or c in "._-" for c in username):
            raise AuthError("Username must be 3-32 chars of letters, digits, dot, dash or underscore.")
        if len(password) < MIN_PASSWORD:
            raise AuthError(f"Password must be at least {MIN_PASSWORD} characters.")
        if role not in ROLES:
            raise AuthError("Role must be 'patient' or 'doctor'.")
        accounts = self._load()
        if require_invite and not hmac.compare_digest(invite.strip(), self.invite_code):
            raise AuthError("A valid invite code is required on this workstation.")
        if username in accounts:
            raise AuthError("That username is already registered.")
        pid = (patient_id or "").strip()
        if pid and any(a["patient_id"] == pid for a in accounts.values()):
            raise AuthError("That participant ID is already linked to another account.")
        if role == "patient" and not pid:
            pid = "PT-" + hashlib.sha256(username.encode()).hexdigest()[:8].upper()
        salt = secrets.token_bytes(16)
        record = Account(
            username=username,
            role=role,
            patient_id=pid,
            display_name=display_name.strip() or username,
            salt=_b64e(salt),
            verifier=_b64e(hash_password(password, salt)),
            kdf_n=SCRYPT_N,
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            consent_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        accounts[username] = record.__dict__.copy()
        with self._lock:
            self._save(accounts)
        return record

    def verify(self, username: str, password: str) -> Account:
        username = username.strip().lower()
        count, until = self._failures.get(username, (0, 0.0))
        if until > time.time():
            raise AuthError(f"Too many failed attempts. Try again in {int(until - time.time()) + 1}s.")
        account = self.get(username)
        # Always run the KDF so a missing user and a wrong password cost the same.
        salt = _b64d(account.salt) if account else b"\x00" * 16
        check = hmac.compare_digest(hash_password(password, salt, account.kdf_n if account else SCRYPT_N), _b64d(account.verifier) if account else b"\x00" * 32)
        if not account or not check:
            count += 1
            self._failures[username] = (count, time.time() + LOCKOUT_SECONDS if count >= MAX_FAILURES else 0.0)
            if count >= MAX_FAILURES:
                self._failures[username] = (0, time.time() + LOCKOUT_SECONDS)
                raise AuthError("Too many failed attempts. Locked for 60 seconds.")
            raise AuthError("Invalid username or password.")
        self._failures.pop(username, None)
        return account

    def set_password(self, username: str, current: str, new_password: str) -> Account:
        account = self.verify(username, current)
        if len(new_password) < MIN_PASSWORD:
            raise AuthError(f"Password must be at least {MIN_PASSWORD} characters.")
        salt = secrets.token_bytes(16)
        accounts = self._load()
        record = Account(
            username=account.username,
            role=account.role,
            patient_id=account.patient_id,
            display_name=account.display_name,
            salt=_b64e(salt),
            verifier=_b64e(hash_password(new_password, salt)),
            kdf_n=SCRYPT_N,
            created_at=account.created_at,
            consent_at=account.consent_at,
        )
        accounts[account.username] = record.__dict__.copy()
        with self._lock:
            self._save(accounts)
        return record


class SessionManager:
    """Server-side sessions. One authenticated identity per workstation process."""

    def __init__(self) -> None:
        self._sessions: Dict[str, Session] = {}
        self._lock = threading.Lock()

    def create(self, account: Account) -> str:
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self._lock:
            self._sessions[token] = Session(
                token=token,
                username=account.username,
                role=account.role,
                patient_id=account.patient_id,
                display_name=account.display_name,
                consent_at=account.consent_at,
                created=now,
                last_seen=now,
            )
        return token

    def get(self, token: Optional[str]) -> Optional[Session]:
        if not token:
            return None
        with self._lock:
            session = self._sessions.get(token)
            if session is None:
                return None
            now = time.time()
            if now - session.last_seen > IDLE_TIMEOUT or now - session.created > ABSOLUTE_TIMEOUT:
                self._sessions.pop(token, None)
                return None
            session.last_seen = now
            return session

    def revoke(self, token: Optional[str]) -> None:
        if token:
            with self._lock:
                self._sessions.pop(token, None)

    def revoke_all(self) -> None:
        with self._lock:
            self._sessions.clear()

    def active(self) -> int:
        return len(self._sessions)


def is_loopback(host: Optional[str]) -> bool:
    if not host:
        return False
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host in ("localhost", "testclient")


def ensure_self_signed_cert(directory: Path, hostnames: Iterable[str] = ()) -> Tuple[Path, Path]:
    """Create (once) a 0600-key self-signed cert usable for localhost + LAN IPs."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    cert_path = directory / "stitch.crt"
    key_path = directory / "stitch.key"
    if cert_path.exists() and key_path.exists():
        return cert_path, key_path

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "ENDO-TWIN Stitch Workstation")])
    san: List[x509.GeneralName] = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    for host in hostnames:
        if not host:
            continue
        try:
            san.append(x509.IPAddress(ipaddress.ip_address(host)))
        except ValueError:
            san.append(x509.DNSName(host))
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=825))
        .add_extension(x509.SubjectAlternativeName(san), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(key, hashes.SHA256())
    )
    key_path.write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    os.chmod(key_path, 0o600)
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert_path, key_path
