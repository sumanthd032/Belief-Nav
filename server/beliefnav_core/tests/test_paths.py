from pathlib import Path

import pytest

from beliefnav_core import paths


def test_repo_root_holds_the_project_files():
    root = paths.repo_root()
    assert (root / "CONTRIBUTING.md").is_file()
    assert (root / "server" / "pyproject.toml").is_file()


def test_data_root_defaults_to_home(monkeypatch):
    monkeypatch.delenv(paths.DATA_ENV, raising=False)
    assert paths.data_root() == Path("~/bn-data").expanduser().resolve()


def test_data_root_reads_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv(paths.DATA_ENV, str(tmp_path / "data"))
    assert paths.data_root() == (tmp_path / "data").resolve()


def test_data_root_inside_the_repository_is_rejected(monkeypatch):
    monkeypatch.setenv(paths.DATA_ENV, str(paths.repo_root() / "data"))
    with pytest.raises(paths.DataPathError, match="inside the repository"):
        paths.data_root()


def test_data_root_on_the_windows_mount_is_rejected(monkeypatch):
    monkeypatch.setenv(paths.DATA_ENV, "/mnt/c/Users/someone/bn-data")
    with pytest.raises(paths.DataPathError, match="/mnt/c"):
        paths.data_root()


def test_hf_home_reads_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv(paths.HF_ENV, str(tmp_path / "hf"))
    assert paths.hf_home() == (tmp_path / "hf").resolve()
    monkeypatch.delenv(paths.HF_ENV)
    assert paths.hf_home() == Path("~/.cache/huggingface").expanduser().resolve()
