"""Launch the real CLI process against a fake local OpenAI-compatible server."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fake_openai import MODEL, fake_server, reply

from agent_project.consts import AGENTIC_HOME_ENV

_TIMEOUT_S = 60


@pytest.mark.slow
def test_cli_process_completes_a_turn_with_local_backend(tmp_path: Path) -> None:
    with fake_server([reply("Printer is in the hallway closet.")]) as (base, received):
        (tmp_path / ".env").write_text(
            f"API_PROVIDER=local\nLOCAL_API_BASE={base}\nLOCAL_MODEL={MODEL}\n",
            encoding="utf-8",
        )
        env = {**os.environ, AGENTIC_HOME_ENV: str(tmp_path / "home")}
        done = subprocess.run(
            [sys.executable, "-m", "agent_project", "--cli", "Where is the printer?"],
            cwd=tmp_path,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_S,
        )
    assert done.returncode == 0, done.stderr
    assert "Printer is in the hallway closet." in done.stdout
    assert "stop=completed" in done.stdout
    assert received[0]["model"] == MODEL
