"""Where BeliefNav reads data, models, fixtures and schemas.

Data and models never live in the repository (CONTRIBUTING.md, rule 10). The data
root comes from ``$BELIEFNAV_DATA`` and the model cache from ``$HF_HOME``.
Fixtures and schemas are small, versioned files inside the repository.
"""

from __future__ import annotations

import os
from pathlib import Path

DATA_ENV = "BELIEFNAV_DATA"
HF_ENV = "HF_HOME"
REPO_ENV = "BELIEFNAV_REPO"

DEFAULT_DATA_ROOT = Path("~/bn-data")
DEFAULT_HF_HOME = Path("~/.cache/huggingface")

# On WSL the Windows drive is mounted here; it is far too slow for data.
WSL_WINDOWS_MOUNT = Path("/mnt/c")


class DataPathError(ValueError):
    """A data path breaks the project's storage rules."""


def _env_path(name: str, default: Path) -> Path:
    value = os.environ.get(name, "").strip()
    return Path(value or default).expanduser().resolve()


def repo_root() -> Path:
    """Return the repository root (the folder holding CONTRIBUTING.md and server/)."""
    override = os.environ.get(REPO_ENV, "").strip()
    if override:
        return Path(override).expanduser().resolve()
    for parent in Path(__file__).resolve().parents:
        if (parent / "CONTRIBUTING.md").is_file() and (parent / "server").is_dir():
            return parent
    raise FileNotFoundError(
        f"repository root not found above {__file__}; set ${REPO_ENV}"
    )


def check_data_root(path: Path) -> Path:
    """Reject data roots inside the repository or on the WSL Windows mount."""
    path = path.expanduser().resolve()
    if path.is_relative_to(WSL_WINDOWS_MOUNT):
        raise DataPathError(f"data root {path} is on {WSL_WINDOWS_MOUNT}")
    try:
        repo = repo_root()
    except FileNotFoundError:
        return path
    if path.is_relative_to(repo):
        raise DataPathError(f"data root {path} is inside the repository {repo}")
    return path


def data_root() -> Path:
    """The data root: ``$BELIEFNAV_DATA`` or ``~/bn-data``, checked."""
    return check_data_root(_env_path(DATA_ENV, DEFAULT_DATA_ROOT))


def hf_home() -> Path:
    """The model cache: ``$HF_HOME`` or ``~/.cache/huggingface``."""
    return _env_path(HF_ENV, DEFAULT_HF_HOME)


def fixtures_dir() -> Path:
    return repo_root() / "fixtures"


def schemas_dir() -> Path:
    return repo_root() / "schemas"
