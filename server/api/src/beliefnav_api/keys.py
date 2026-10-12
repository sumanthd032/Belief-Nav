"""Per-device API keys (S5.9, D-0089; docs/06 §2.7).

A key reads ``bn_<key id>_<secret>``: the key id finds the entry, the secret
proves possession. The server stores only the SHA-256 of the secret, in a JSON
file outside git that only its owner can read. The secret carries 256 random
bits, so a plain hash is enough; no password-style stretching is needed.
Revocation takes effect at the next request: the file is reloaded whenever it
changes.

Issue, list and revoke keys on the server:
    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu \\
        python -m beliefnav_api.keys issue --device "galaxy-a56-team"
    ... python -m beliefnav_api.keys list
    ... python -m beliefnav_api.keys revoke KEY_ID
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import secrets
import threading
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

PREFIX = "bn"
HEADER = "X-API-Key"
DEFAULT_PATH = "~/.config/beliefnav/api-keys.json"
ID_BYTES = 4
SECRET_BYTES = 32


@dataclass(frozen=True)
class KeyEntry:
    key_id: str
    device: str
    secret_sha256: str
    created: str
    revoked: str | None = None


def _digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class KeyStore:
    """The key file, reloaded when it changes on disk."""

    def __init__(self, path: Path | str = DEFAULT_PATH):
        self.path = Path(path).expanduser()
        self._lock = threading.Lock()
        self._stamp: tuple[int, int] | None = None
        self._entries: dict[str, KeyEntry] = {}

    def _load(self) -> dict[str, KeyEntry]:
        with self._lock:
            try:
                st = self.path.stat()
            except FileNotFoundError:
                self._stamp, self._entries = None, {}
                return self._entries
            stamp = (st.st_mtime_ns, st.st_size)
            if stamp != self._stamp:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                self._entries = {e["key_id"]: KeyEntry(**e) for e in raw["keys"]}
                self._stamp = stamp
            return self._entries

    def entries(self) -> list[KeyEntry]:
        return list(self._load().values())

    def check(self, presented: str | None) -> KeyEntry | None:
        """The live entry for a presented key, or None."""
        if not presented:
            return None
        parts = presented.split("_", 2)
        if len(parts) != 3 or parts[0] != PREFIX:
            return None
        entry = self._load().get(parts[1])
        if entry is None or entry.revoked is not None:
            return None
        if not hmac.compare_digest(entry.secret_sha256, _digest(parts[2])):
            return None
        return entry

    def _write(self, entries: list[KeyEntry]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"keys": [asdict(e) for e in entries]}, fh, indent=2)
            fh.write("\n")
        os.replace(tmp, self.path)

    def issue(self, device: str) -> tuple[KeyEntry, str]:
        """A new key for a device; the full key is returned only here."""
        entries = self.entries()
        taken = {e.key_id for e in entries}
        key_id = secrets.token_hex(ID_BYTES)
        while key_id in taken:
            key_id = secrets.token_hex(ID_BYTES)
        secret = secrets.token_urlsafe(SECRET_BYTES)
        entry = KeyEntry(key_id, device, _digest(secret), _now())
        self._write([*entries, entry])
        return entry, f"{PREFIX}_{key_id}_{secret}"

    def revoke(self, key_id: str) -> KeyEntry:
        entries = self.entries()
        for i, e in enumerate(entries):
            if e.key_id == key_id:
                if e.revoked is None:
                    entries[i] = KeyEntry(**{**asdict(e), "revoked": _now()})
                    self._write(entries)
                return entries[i]
        raise KeyError(key_id)


def main() -> None:
    parser = argparse.ArgumentParser(description="Issue, list and revoke API keys.")
    parser.add_argument("--file", default=DEFAULT_PATH, help="the key file")
    cmd = parser.add_subparsers(dest="cmd", required=True)
    issue = cmd.add_parser("issue", help="issue a key for one device")
    issue.add_argument("--device", required=True, help="a name for the device")
    cmd.add_parser("list", help="list keys (never the secrets)")
    revoke = cmd.add_parser("revoke", help="revoke a key")
    revoke.add_argument("key_id")
    args = parser.parse_args()
    store = KeyStore(args.file)
    if args.cmd == "issue":
        entry, key = store.issue(args.device)
        print(f"key id {entry.key_id} for {entry.device}. The key, shown only once:")
        print(key)
    elif args.cmd == "list":
        for e in store.entries():
            state = f"revoked {e.revoked}" if e.revoked else "active"
            print(f"{e.key_id}  {e.device}  created {e.created}  {state}")
    else:
        try:
            e = store.revoke(args.key_id)
        except KeyError:
            parser.exit(1, f"no key with id {args.key_id}\n")
        print(f"{e.key_id} ({e.device}) revoked {e.revoked}")


if __name__ == "__main__":
    main()
