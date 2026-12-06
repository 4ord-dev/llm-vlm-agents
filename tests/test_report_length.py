"""REPORT.md fits two pages: words, lines, tables, and no big diagram."""

import re
from pathlib import Path

from agent_project.checkpoint_report import render_report

ROOT = Path(__file__).resolve().parent.parent
MAX_WORDS = 900
MAX_LINES = 110
MAX_TABLES = 2
MAX_TABLE_ROWS = 8
MAX_DIAGRAM_LINES = 30
REQUIRED_SECTIONS = (
    "Goal and scope",
    "Method and architecture",
    "Results",
    "Failure before and after",
    "RAG",
    "Release recommendation",
    "Limitations",
)


def _tables(text: str) -> list[list[str]]:
    tables: list[list[str]] = []
    current: list[str] = []
    for line in text.splitlines():
        if line.startswith("|"):
            current.append(line)
            continue
        if current:
            tables.append(current)
            current = []
    if current:
        tables.append(current)
    return tables


def _check_budget(text: str) -> None:
    assert len(re.findall(r"\S+", text)) <= MAX_WORDS
    assert len(text.splitlines()) <= MAX_LINES
    tables = _tables(text)
    assert len(tables) <= MAX_TABLES
    assert all(len(table) - 2 <= MAX_TABLE_ROWS for table in tables)
    diagrams = re.findall(r"```mermaid\n(.*?)```", text, re.DOTALL)
    assert all(len(block.splitlines()) <= MAX_DIAGRAM_LINES for block in diagrams)
    for section in REQUIRED_SECTIONS:
        assert section in text


def test_committed_report_fits_two_pages() -> None:
    _check_budget((ROOT / "REPORT.md").read_text(encoding="utf-8"))


def test_report_without_results_still_fits(tmp_path: Path) -> None:
    folder = tmp_path / "evidence"
    folder.mkdir()
    text = render_report(folder)
    _check_budget(text)
    assert "Not measured yet" in text


def test_committed_report_is_fully_measured() -> None:
    text = (ROOT / "REPORT.md").read_text(encoding="utf-8")
    assert "Not measured yet" not in text
