"""The Kotlin engine from Python, through the replay runner's interactive mode.

The engine runs exactly as on the phone (D-0023): Python only feeds events
and reads the belief and decision trace back. Build the runner first with
``cd apps/android && ./gradlew :replay:installDist``.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from beliefnav_core.paths import repo_root
from beliefnav_core.schemas.common import Schema

JAVA_HOME_ENV = "BELIEFNAV_JAVA_HOME"
# The JDK bundled with Android Studio (D-0033), used when present.
DEFAULT_JBR = Path("~/.local/opt/android-studio/jbr").expanduser()


def replay_binary() -> Path:
    return repo_root() / "apps/android/replay/build/install/replay/bin/replay"


def available() -> bool:
    return replay_binary().is_file()


def _java_env() -> dict[str, str]:
    env = os.environ.copy()
    home = os.environ.get(JAVA_HOME_ENV)
    if home:
        env["JAVA_HOME"] = home
    elif DEFAULT_JBR.is_dir():
        env["JAVA_HOME"] = str(DEFAULT_JBR)
    return env


class Engine:
    """One engine process; sessions are separated by their ``session_start``."""

    def __init__(
        self,
        bundle: Path,
        configs: dict[str, Any] | None = None,
        step_free: bool = False,
        prompts: bool = True,
    ) -> None:
        if not available():
            raise FileNotFoundError(
                f"{replay_binary()} is missing: run ./gradlew :replay:installDist"
            )
        args = [str(replay_binary()), "--bundle", str(bundle), "--interactive"]
        self._config_file = None
        if configs:
            fd, name = tempfile.mkstemp(prefix="beliefnav-config-", suffix=".json")
            with os.fdopen(fd, "w") as f:
                json.dump(configs, f)
            self._config_file = Path(name)
            args += ["--config", name]
        if step_free:
            args.append("--step-free")
        if not prompts:
            args.append("--no-prompts")
        self.proc = subprocess.Popen(
            args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=_java_env(),
        )

    def feed(self, event: Schema | dict[str, Any]) -> list[dict[str, Any]]:
        """Send one event; return the trace events it produced."""
        if isinstance(event, Schema):
            line = event.model_dump_json(exclude_none=True)
        else:
            line = json.dumps(event)
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()
        reply = self.proc.stdout.readline()
        if not reply:
            err = self.proc.stderr.read() if self.proc.stderr else ""
            raise RuntimeError(f"replay runner stopped: {err[-2000:]}")
        return json.loads(reply)["out"]

    def query_due(
        self,
        t_ns: int,
        walked_m: float,
        in_flight: int = 0,
        tracking: bool = True,
        angular_speed_deg_s: float = 0.0,
        pitch_deg: float = 0.0,
    ) -> str | None:
        """The phone's query schedule at ``t_ns``: the priority to send with
        (the runner records the send), or None to wait."""
        line = json.dumps(
            {
                "type": "query_due",
                "t_ns": t_ns,
                "walked_m": walked_m,
                "in_flight": in_flight,
                "tracking": tracking,
                "angular_speed_deg_s": angular_speed_deg_s,
                "pitch_deg": pitch_deg,
            }
        )
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()
        reply = self.proc.stdout.readline()
        if not reply:
            err = self.proc.stderr.read() if self.proc.stderr else ""
            raise RuntimeError(f"replay runner stopped: {err[-2000:]}")
        return json.loads(reply)["due"]

    def close(self) -> None:
        if self.proc.stdin:
            self.proc.stdin.close()
        self.proc.wait(timeout=30)
        if self._config_file:
            self._config_file.unlink(missing_ok=True)

    def __enter__(self) -> Engine:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
