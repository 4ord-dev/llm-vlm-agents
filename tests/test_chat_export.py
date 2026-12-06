"""Chat export: Markdown and JSON carry virtual paths only."""

import json
from pathlib import Path

from agent_project.chat_export import export_json, export_markdown
from agent_project.settings import load_settings
from agent_project.status_line import format_run_stats

_HOST = "/Users/someone/private/photo.png"
_SESSION = {
    "title": "Board check",
    "turns": [
        {
            "goal": "What does this say?",
            "answer": "SHIP",
            "cited": ["/data/board-ship.png"],
            "attachments": [{"virtual": "/data/board-ship.png", "host": _HOST}],
            "interactive": [{"title": "w", "spec": {}}],
        }
    ],
}


def test_markdown_lists_turns_with_virtual_paths_only() -> None:
    text = export_markdown(_SESSION)
    assert text.startswith("# Board check")
    assert "## You" in text and "What does this say?" in text
    assert "`/data/board-ship.png`" in text
    assert "/Users/" not in text


def test_json_has_no_host_paths_or_widget_specs() -> None:
    raw = export_json(_SESSION)
    payload = json.loads(raw)
    assert payload["title"] == "Board check"
    assert payload["turns"][0]["attachments"] == ["/data/board-ship.png"]
    assert "interactive" not in payload["turns"][0]
    assert _HOST not in raw


def test_empty_chat_still_exports() -> None:
    assert export_markdown({}).startswith("# New chat")
    assert json.loads(export_json({}))["turns"] == []


def test_run_stats_show_local_cost_as_na() -> None:
    local = format_run_stats("local", 3, 1200, 4.2, 0.0)
    assert local == "3 steps · 1200 tokens · 4s · cost: n/a (local)"
    paid = format_run_stats("openrouter", 1, 10, 1.0, 0.0012)
    assert paid.startswith("1 step ·") and paid.endswith("cost: 0.0012")


def test_translucency_setting_reads_env(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("TRANSLUCENCY", raising=False)
    assert load_settings(tmp_path / "none.env", tmp_path).translucency == "auto"
    monkeypatch.setenv("TRANSLUCENCY", "off")
    assert load_settings(tmp_path / "none.env", tmp_path).translucency == "off"
    monkeypatch.setenv("TRANSLUCENCY", "banana")
    assert load_settings(tmp_path / "none.env", tmp_path).translucency == "auto"
