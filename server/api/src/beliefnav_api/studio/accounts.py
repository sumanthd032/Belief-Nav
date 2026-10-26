"""Map Studio accounts and sign-in (S8.1, D-0133).

Accounts live in one JSON file (mode 600, outside git): user name, role,
a salted scrypt hash of the password, and whether the password must be
changed at the next sign-in. Sign-in returns a random bearer token; the
server keeps only its SHA-256, with an expiry, in memory, so a restart
signs everyone out.

Roles (``ARCHITECTURE.md §4.3``, ``PRODUCT.md``):
- admin: everything, including publishing and rolling back;
- mapmaker: edits drafts (graph, places, knowledge), no publishing;
- reviewer: a customer's reviewer, edits names, knowledge and visibility
  of places, no graph edits, no publishing.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from beliefnav_core.config import StudioConfig


class Role(StrEnum):
    ADMIN = "admin"
    MAPMAKER = "mapmaker"
    REVIEWER = "reviewer"


# What each role may do.
CAN = {
    "publish": {Role.ADMIN},
    "edit_graph": {Role.ADMIN, Role.MAPMAKER},
    "edit_places": {Role.ADMIN, Role.MAPMAKER, Role.REVIEWER},
    "create_draft": {Role.ADMIN, Role.MAPMAKER},
    "manage_accounts": {Role.ADMIN},
    "read_feedback": {Role.ADMIN, Role.MAPMAKER, Role.REVIEWER},
}

SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}
MIN_PASSWORD = 10
TOKEN_TTL_S = 12 * 3600


def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    salt = salt or os.urandom(16)
    h = hashlib.scrypt(password.encode("utf-8"), salt=salt, **SCRYPT)
    return salt.hex(), h.hex()


def check_password(password: str, salt_hex: str, hash_hex: str) -> bool:
    _, h = hash_password(password, bytes.fromhex(salt_hex))
    return hmac.compare_digest(h, hash_hex)


def user_key(user: str) -> str:
    """How user names compare: without surrounding spaces and ignoring case,
    in the account store and in ``LoginGuard`` alike (D-0172)."""
    return user.strip().lower()


class LoginGuard:
    """Failed sign-ins per user name and per client address (D-0163). When
    either reaches ``login_max_failures`` within ``login_window_s``, sign-in
    is refused until ``login_lockout_s`` after the last failure."""

    def __init__(self, cfg: StudioConfig | None = None):
        self.cfg = cfg or StudioConfig()
        self._fails: dict[tuple[str, str], list[float]] = {}
        self._lock = threading.Lock()

    def _keys(self, user: str | None, host: str) -> list[tuple[str, str]]:
        """``user`` None counts against the address only (D-0171)."""
        keys = [("host", host)]
        if user is not None:
            keys.insert(0, ("user", user_key(user)))
        return keys

    def _prune(self, now: float) -> None:
        keep = self.cfg.login_window_s + self.cfg.login_lockout_s
        for k in [k for k, v in self._fails.items() if now - v[-1] > keep]:
            del self._fails[k]

    def blocked_for(
        self, user: str | None, host: str, now: float | None = None
    ) -> float:
        """Seconds until sign-in is allowed again (0 when allowed)."""
        now = time.time() if now is None else now
        with self._lock:
            self._prune(now)
            wait = 0.0
            for k in self._keys(user, host):
                times = self._fails.get(k, [])
                recent = [t for t in times if now - t <= self.cfg.login_window_s]
                if len(recent) >= self.cfg.login_max_failures:
                    wait = max(wait, times[-1] + self.cfg.login_lockout_s - now)
            return max(wait, 0.0)

    def failed(self, user: str | None, host: str, now: float | None = None) -> None:
        now = time.time() if now is None else now
        with self._lock:
            for k in self._keys(user, host):
                self._fails.setdefault(k, []).append(now)

    def succeeded(self, user: str) -> None:
        # Only the user's count: a correct password for one account must not
        # clear the failures an address collected against others.
        with self._lock:
            self._fails.pop(self._keys(user, "")[0], None)


@dataclass
class Session:
    user: str
    role: Role
    expires: float


class AccountStore:
    def __init__(self, path: Path | str, ttl_s: float = TOKEN_TTL_S):
        self.path = Path(path)
        self.ttl_s = ttl_s
        self._sessions: dict[str, Session] = {}

    def _load(self) -> dict:
        if not self.path.exists():
            return {"users": {}}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        with _private(tmp, os.O_TRUNC) as fh:
            fh.write(json.dumps(data, indent=1) + "\n")
        tmp.replace(self.path)

    def users(self) -> dict[str, dict]:
        return {
            u: {"role": d["role"], "must_change": d["must_change"]}
            for u, d in self._load()["users"].items()
        }

    @staticmethod
    def _name_in(data: dict, user: str) -> str | None:
        key = user_key(user)
        return next((u for u in data["users"] if user_key(u) == key), None)

    def name_of(self, user: str) -> str | None:
        """The stored account name ``user`` refers to ("ADA " is "ada")."""
        return self._name_in(self._load(), user)

    def create(self, user: str, role: Role, password: str | None = None) -> str:
        """Add an account; returns its one-time password."""
        data = self._load()
        if self._name_in(data, user) is not None:
            raise ValueError(f"account {user} exists")
        password = password or secrets.token_urlsafe(12)
        salt, h = hash_password(password)
        data["users"][user] = {
            "role": Role(role).value,
            "salt": salt,
            "hash": h,
            "must_change": True,
            "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        self._save(data)
        return password

    def sign_in(self, user: str, password: str) -> tuple[str, Session] | None:
        data = self._load()
        name = self._name_in(data, user)
        d = data["users"][name] if name is not None else None
        if d is None or not check_password(password, d["salt"], d["hash"]):
            return None
        token = secrets.token_urlsafe(32)
        s = Session(name, Role(d["role"]), time.time() + self.ttl_s)
        self._sessions[hashlib.sha256(token.encode()).hexdigest()] = s
        return token, s

    def session(self, token: str | None) -> Session | None:
        if not token:
            return None
        key = hashlib.sha256(token.encode()).hexdigest()
        s = self._sessions.get(key)
        if s is None or s.expires < time.time():
            self._sessions.pop(key, None)
            return None
        return s

    def sign_out(self, token: str) -> None:
        self._sessions.pop(hashlib.sha256(token.encode()).hexdigest(), None)

    def must_change(self, user: str) -> bool:
        return bool(self._load()["users"].get(user, {}).get("must_change", False))

    def change_password(self, user: str, old: str, new: str) -> None:
        data = self._load()
        d = data["users"].get(user)
        if d is None or not check_password(old, d["salt"], d["hash"]):
            raise PermissionError("the old password is wrong")
        if len(new) < MIN_PASSWORD or new == old:
            raise ValueError(f"a new password needs {MIN_PASSWORD} characters or more")
        d["salt"], d["hash"] = hash_password(new)
        d["must_change"] = False
        self._save(data)


DEFAULT_PATH = Path.home() / ".config/beliefnav/studio-accounts.json"


def _private(path: Path, mode: int):
    """A text file opened for writing that is never readable by others: it
    is created with mode 600, and an existing file is set to 600 before
    anything is written."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | mode, 0o600)
    os.fchmod(fd, 0o600)
    return os.fdopen(fd, "w", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """``python -m beliefnav_api.studio.accounts create USER ROLE`` prints
    nothing secret: the one-time password is appended to a mode-600 file."""
    import argparse

    ap = argparse.ArgumentParser(description="Map Studio accounts")
    ap.add_argument("--file", type=Path, default=DEFAULT_PATH)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create", help="create an account with a one-time password")
    c.add_argument("user")
    c.add_argument("role", choices=[r.value for r in Role])
    c.add_argument(
        "--passwords",
        type=Path,
        default=Path.home() / ".config/beliefnav/studio-initial-passwords.txt",
        help="file the one-time password is appended to (mode 600)",
    )
    sub.add_parser("list", help="list accounts (never passwords)")
    args = ap.parse_args(argv)
    store = AccountStore(args.file)
    if args.cmd == "list":
        for u, d in store.users().items():
            print(f"{u:12} {d['role']:9} must_change={d['must_change']}")
        return 0
    pw = store.create(args.user, Role(args.role))
    args.passwords.parent.mkdir(parents=True, exist_ok=True)
    with _private(args.passwords, os.O_APPEND) as f:
        f.write(f"{args.user}\t{args.role}\t{pw}\n")
    print(f"created {args.user} ({args.role}); one-time password in {args.passwords}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
