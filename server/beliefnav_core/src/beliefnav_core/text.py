"""Scene-text normalisation shared by the map builder and the simulator
(docs/08 §5 step 2). The phone compares texts through its own
``TextMatch.canonical``, which also folds O into 0 and I into 1."""

from __future__ import annotations


def normalise_text(text: str) -> str:
    """Upper case, letters and digits only: "ISE - UG - CR 504" becomes
    "ISEUGCR504"."""
    return "".join(ch for ch in text.upper() if ch.isascii() and ch.isalnum())
