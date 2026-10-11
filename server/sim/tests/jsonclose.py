"""Compare generated JSON with committed JSON, allowing last-bit float
differences between machines (other C libraries may round trigonometry
slightly differently)."""

import json
import math

REL = 1e-9


def close(a, b, where="") -> None:
    if isinstance(a, dict):
        assert isinstance(b, dict) and a.keys() == b.keys(), f"{where}: keys differ"
        for k in a:
            close(a[k], b[k], f"{where}/{k}")
    elif isinstance(a, list):
        assert isinstance(b, list) and len(a) == len(b), f"{where}: lengths differ"
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            close(x, y, f"{where}[{i}]")
    elif isinstance(a, float) or isinstance(b, float):
        assert math.isclose(a, b, rel_tol=REL, abs_tol=REL), f"{where}: {a} != {b}"
    else:
        assert a == b, f"{where}: {a!r} != {b!r}"


def texts_close(committed: str, generated: str, name: str) -> None:
    """Whole files: JSON documents or JSON lines."""
    if committed == generated:
        return
    a_lines = [line for line in committed.splitlines() if line.strip()]
    b_lines = [line for line in generated.splitlines() if line.strip()]
    if name.endswith(".jsonl"):
        assert len(a_lines) == len(b_lines), f"{name}: line counts differ"
        for i, (x, y) in enumerate(zip(a_lines, b_lines, strict=True)):
            close(json.loads(x), json.loads(y), f"{name}:{i + 1}")
    else:
        close(json.loads(committed), json.loads(generated), name)
