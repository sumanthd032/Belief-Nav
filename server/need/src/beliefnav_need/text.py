"""Text helpers shared by retrieval, the stub model and the classifier."""

from __future__ import annotations

import re

WORD = re.compile(r"[a-z0-9]+")
_STOPWORDS = """
a an and any am are at be can do for from get have here how i in is it me my
need of on or please so some the there this to want we where which with you
your now hi sorry excuse quickly
"""
STOPWORDS = frozenset(_STOPWORDS.split())
# Suffixes removed by ``stem``, longest first; the stem keeps at least
# ``MIN_STEM`` letters.
SUFFIXES = ("ing", "ies", "er", "es", "s", "e")
MIN_STEM = 3


def words(text: str) -> list[str]:
    return WORD.findall(text.lower())


def _strip(word: str) -> str:
    for suf in SUFFIXES:
        if suf == "s" and word.endswith("ss"):
            continue
        if word.endswith(suf) and len(word) - len(suf) >= MIN_STEM:
            return word[: -len(suf)] + ("y" if suf == "ies" else "")
    return word


def stem(word: str) -> str:
    """A crude stemmer: enough to match "charging" with "charger"."""
    return _strip(_strip(word))


def terms(text: str) -> set[str]:
    """Stemmed content words."""
    return {stem(w) for w in words(text) if w not in STOPWORDS}


def code(text: str) -> str:
    """docs/08 §5 normalisation: upper case, letters and digits only."""
    return "".join(ch for ch in text.upper() if ch.isalnum())
