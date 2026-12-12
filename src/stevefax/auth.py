"""Sign-in for /settings: one password for the household, off until someone sets it.

The password is kept as a scrypt hash in ``settings.json``, with the key that signs the session
cookie. Every check reads the file again, so ``stevefax reset-password`` (run in the container)
takes effect at once. The pages and the remote stay open: only /settings needs the password.
"""

import hashlib
import hmac
import secrets
import time
from pathlib import Path
from typing import Any

from stevefax import settings

COOKIE = "stevefax_session"
SESSION_S = 30 * 86400
MIN_LEN, MAX_LEN = 8, 200
TRIES, TRIES_S = 5, 60  # wrong passwords allowed a minute, from anyone, before sign-in pauses


def _scrypt(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()


class Auth:
    def __init__(self, data: Path) -> None:
        self.file = data / "settings.json"
        self.failures: list[float] = []

    def _read(self) -> dict[str, Any]:
        return settings.read(self.file).get("auth") or {}

    @property
    def on(self) -> bool:
        return bool(self._read().get("hash"))

    def set_password(self, new: str, repeat: str) -> str | None:
        """Turn sign-in on or change the password. Signs every browser out. An error, or None."""
        if new != repeat:
            return "The two passwords don't match."
        if not MIN_LEN <= len(new) <= MAX_LEN:
            return f"Use a password of {MIN_LEN} to {MAX_LEN} characters."
        salt = secrets.token_hex(16)
        settings.update(self.file, auth={"hash": _scrypt(new, salt), "salt": salt, "key": secrets.token_hex(32)})
        return None

    def clear(self) -> None:
        """Turn sign-in off."""
        settings.update(self.file, auth={})

    def check(self, password: str) -> str | None:
        """None when the password is right; otherwise why not."""
        now = time.time()
        self.failures = [t for t in self.failures if now - t < TRIES_S]
        if len(self.failures) >= TRIES:
            return "Too many wrong passwords. Wait a minute, then try again."
        a = self._read()
        if a.get("hash") and hmac.compare_digest(_scrypt(password[:MAX_LEN], a["salt"]), a["hash"]):
            return None
        self.failures.append(now)
        return "That password isn't right."

    def _sign(self, expires: int, key: str) -> str:
        return hmac.new(bytes.fromhex(key), str(expires).encode(), hashlib.sha256).hexdigest()

    def session(self) -> str:
        """A cookie value that stays good for 30 days, or until the password changes."""
        expires = int(time.time()) + SESSION_S
        return f"{expires}.{self._sign(expires, self._read()['key'])}"

    def valid(self, cookie: str) -> bool:
        a = self._read()
        expires, _, sig = cookie.partition(".")
        if not (a.get("key") and expires.isdigit() and int(expires) > time.time()):
            return False
        return hmac.compare_digest(sig, self._sign(int(expires), a["key"]))
