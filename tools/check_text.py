#!/usr/bin/env python3
"""Text style checker for the Belief-Nav repository.

Fails on characters the project does not allow in code, docs or commit
messages: em dashes, en dashes, horizontal bars, emoji and emoji
modifiers. Also warns on a short list of filler phrases.

Usage:
    tools/check_text.py FILE [FILE ...]   check the given files
    tools/check_text.py --all             check every tracked text file
    tools/check_text.py --message FILE    check a commit message file

Exit status is 1 when a forbidden character is found, 0 otherwise.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

# Code points that are never allowed.
FORBIDDEN_CHARS = {
    chr(0x2013): "en dash (use '-' or 'to')",
    chr(0x2014): "em dash (use ',', ':' or a new sentence)",
    chr(0x2015): "horizontal bar",
    chr(0xFE0F): "emoji variation selector",
    chr(0x200D): "zero-width joiner",
}

# Code point ranges that are never allowed (emoji and pictographs).
FORBIDDEN_RANGES = [
    (0x1F000, 0x1FAFF, "emoji or pictograph"),
    (0x2600, 0x27BF, "symbol or dingbat (write the word instead)"),
    (0x2B50, 0x2B55, "star or circle symbol"),
]

# Phrases that read as filler. Reported as warnings only.
WARN_PHRASES = [
    "delve",
    "as an ai",
    "i hope this helps",
    "it's worth noting",
    "in today's fast-paced",
    "seamlessly",
    "leverage the power",
]

# Files and folders that are not checked.
SKIP_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".pdf", ".zip",
    ".jar", ".keystore", ".ttf", ".otf", ".woff", ".woff2", ".bin",
    ".npy", ".h5", ".parquet", ".bnav", ".mp4",
}
SKIP_PARTS = {".git", "node_modules", "build", ".gradle", ".venv", "dist"}


def forbidden_reason(ch: str) -> str | None:
    if ch in FORBIDDEN_CHARS:
        return FORBIDDEN_CHARS[ch]
    cp = ord(ch)
    for lo, hi, reason in FORBIDDEN_RANGES:
        if lo <= cp <= hi:
            return reason
    return None


def should_skip(path: Path) -> bool:
    if path.suffix.lower() in SKIP_SUFFIXES:
        return True
    return any(part in SKIP_PARTS for part in path.parts)


def check_text(
    label: str, text: str, ignore_comment_lines: bool = False, warn_phrases: bool = True
) -> tuple[int, int]:
    errors = 0
    warnings = 0
    for lineno, line in enumerate(text.splitlines(), start=1):
        if ignore_comment_lines and line.startswith("#"):
            continue
        for col, ch in enumerate(line, start=1):
            reason = forbidden_reason(ch)
            if reason:
                print(f"{label}:{lineno}:{col}: forbidden U+{ord(ch):04X} {reason}")
                errors += 1
        if not warn_phrases:
            continue
        lowered = line.lower()
        for phrase in WARN_PHRASES:
            if phrase in lowered:
                print(f"{label}:{lineno}: warning: filler phrase '{phrase}'")
                warnings += 1
    return errors, warnings


def check_file(path: Path) -> tuple[int, int]:
    if should_skip(path) or not path.is_file():
        return 0, 0
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return 0, 0
    is_self = path.resolve() == Path(__file__).resolve()
    return check_text(str(path), text, warn_phrases=not is_self)


def tracked_files() -> list[Path]:
    root = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], check=True, capture_output=True, text=True
    ).stdout.strip()
    out = subprocess.run(
        ["git", "-C", root, "ls-files", "-z"], check=True, capture_output=True
    ).stdout.decode("utf-8")
    return [Path(root) / p for p in out.split("\0") if p]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--all", action="store_true", help="check all tracked files")
    parser.add_argument("--message", type=Path, help="check a commit message file")
    args = parser.parse_args(argv)

    errors = 0
    warnings = 0
    if args.message:
        text = args.message.read_text(encoding="utf-8")
        e, w = check_text("commit message", text, ignore_comment_lines=True)
        errors += e
        warnings += w
    files = tracked_files() if args.all else args.files
    for path in files:
        e, w = check_file(path)
        errors += e
        warnings += w

    if errors:
        print(f"check_text: {errors} forbidden character(s) found", file=sys.stderr)
        return 1
    if warnings:
        print(f"check_text: {warnings} warning(s), no errors", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
