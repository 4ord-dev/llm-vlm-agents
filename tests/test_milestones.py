"""Milestone panel: result parsers, suite runner, dialog, scenarios, presenter."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QMessageBox

from agent_project.consts import (
    LIVE_STOP_ERROR,
    MILESTONE_LATENCY_UNKNOWN,
    MILESTONE_PASS_BASELINE,
    MILESTONE_RESULT_KIND_LIVE,
    MILESTONE_RESULT_KIND_RAG,
    MILESTONE_RESULT_KIND_VISION,
    MILESTONE_SUITE_LIVE,
)
from agent_project.gui.milestones import MilestonesDialog, result_cells, trace_cells
from agent_project.gui.presenter import scale_fonts
from agent_project.gui.suite_runner import SuiteRunner
from agent_project.gui.theme import TOKENS, FontSizes
from agent_project.milestone_results import ResultRow, load_result_rows, load_trace_rows
from agent_project.milestone_suites import suites
from agent_project.rag.index import project_root

EVIDENCE = project_root() / "evidence"
WAIT_MS = 20_000


def _wait(signal_owner, signal_name: str = "finished") -> list:
    loop = QEventLoop()
    result: list = []
    getattr(signal_owner, signal_name).connect(
        lambda *args: (result.extend(args), loop.quit())
    )
    QTimer.singleShot(WAIT_MS, loop.quit)
    loop.exec()
    return result


# ---- parsers ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "name", "count"),
    [
        (MILESTONE_RESULT_KIND_VISION, "vision-results.json", 7),
        (MILESTONE_RESULT_KIND_LIVE, "live-results.json", 11),
        (MILESTONE_RESULT_KIND_RAG, "rag-results.json", 4),
    ],
)
def test_result_parsers_read_the_committed_evidence(kind, name, count) -> None:
    rows = load_result_rows(kind, EVIDENCE / name)
    assert len(rows) == count
    assert all(row.case for row in rows)


def test_vision_row_fields() -> None:
    row = load_result_rows(
        MILESTONE_RESULT_KIND_VISION, EVIDENCE / "vision-results.json"
    )[0]
    assert (row.case, row.expected, row.passed) == (
        "normal-printer-photo",
        "normal",
        True,
    )
    assert row.tokens == 216


def test_live_row_aggregates_runs(tmp_path: Path) -> None:
    path = tmp_path / "live.json"
    runs = [
        {"ok": True, "total_tokens": 10, "cost_usd": 0.2, "latency_ms": 100},
        {"ok": False, "total_tokens": 30, "cost_usd": 0.4, "latency_ms": 300},
    ]
    path.write_text(json.dumps({"cases": [{"id": "x", "kind": "k", "rows": runs}]}))
    row = load_result_rows(MILESTONE_RESULT_KIND_LIVE, path)[0]
    assert (row.got, row.passed, row.tokens, row.latency_ms) == (
        "1/2 runs",
        False,
        20,
        200,
    )
    assert row.cost_usd == pytest.approx(0.3)


def test_broken_or_missing_files_give_no_rows(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{nope")
    assert load_result_rows(MILESTONE_RESULT_KIND_LIVE, bad) == []
    assert load_result_rows(MILESTONE_RESULT_KIND_RAG, tmp_path / "none.json") == []
    assert load_result_rows("", bad) == []


def test_trace_rows_from_committed_traces() -> None:
    rows = load_trace_rows(EVIDENCE / "traces" / "agent-confirmation.jsonl")
    events = {row.event for row in rows}
    assert {"start", "model", "tool", "confirmation", "stop"} <= events
    model = next(row for row in rows if row.event == "model")
    assert model.tokens > 0 and model.latency_ms > 0


def test_suites_mark_paid_runs_and_define_results() -> None:
    by_id = {suite.id: suite for suite in suites()}
    assert by_id["live"].paid and by_id["rag-model"].paid and by_id["traces"].paid
    assert not by_id["vision"].paid and not by_id["rag-rules"].paid
    assert by_id["vision"].result_path().name == "vision-results.json"


# ---- runner -----------------------------------------------------------------


def test_runner_streams_lines_and_progress(qapp, tmp_path: Path) -> None:
    runner = SuiteRunner()
    lines, percents = [], []
    runner.line.connect(lines.append)
    runner.progress.connect(percents.append)
    code = "print('one'); print('[ 50%]'); print('[100%]')"
    runner.start(sys.executable, ["-c", code], tmp_path)
    exit_code, cancelled = _wait(runner)
    assert (exit_code, cancelled) == (0, False)
    assert lines == ["one", "[ 50%]", "[100%]"]
    assert percents == [50, 100]


def test_runner_cancel(qapp, tmp_path: Path) -> None:
    runner = SuiteRunner()
    runner.start(sys.executable, ["-c", "import time; time.sleep(60)"], tmp_path)
    QTimer.singleShot(300, runner.cancel)
    _exit, cancelled = _wait(runner)
    assert cancelled is True
    assert not runner.running()


# ---- dialog -----------------------------------------------------------------


def _dialog(settings, tmp_path: Path) -> MilestonesDialog:
    return MilestonesDialog(lambda: settings, root=tmp_path)


def test_dialog_runs_a_command_and_logs(qapp, tmp_path: Path, make_window) -> None:
    dialog = _dialog(make_window()._chat.settings, tmp_path)
    dialog.start_command(sys.executable, ["-c", "print('hello')"])
    _wait(dialog._runner)
    assert "hello" in dialog.log.toPlainText()
    assert "Finished (exit 0)" in dialog.log.toPlainText()
    assert not dialog.cancel_button.isEnabled()


def test_paid_suite_asks_once_and_declining_runs_nothing(
    qapp, tmp_path: Path, make_window, monkeypatch
) -> None:
    dialog = _dialog(make_window()._chat.settings, tmp_path)
    answers = iter([QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes])
    asked: list[str] = []

    def fake_question(_parent, _title, text):
        asked.append(text)
        return next(answers)

    monkeypatch.setattr(QMessageBox, "question", staticmethod(fake_question))
    live = next(suite for suite in suites() if suite.id == MILESTONE_SUITE_LIVE)
    assert dialog.confirm_paid(live) is False
    assert dialog.confirm_paid(live) is True
    assert dialog.confirm_paid(live) is True
    assert len(asked) == 2
    assert "may cost" in asked[0]


def test_free_suite_does_not_ask(qapp, tmp_path, make_window, monkeypatch) -> None:
    dialog = _dialog(make_window()._chat.settings, tmp_path)
    monkeypatch.setattr(
        QMessageBox, "question", staticmethod(lambda *a: pytest.fail("asked"))
    )
    started = []
    monkeypatch.setattr(dialog._runner, "start", lambda *a: started.append(a))
    vision = next(suite for suite in suites() if suite.id == "vision")
    assert dialog.run_suite(vision) is True
    assert started


def test_reports_and_traces_open(qapp, make_window) -> None:
    dialog = MilestonesDialog(lambda: make_window()._chat.settings)
    dialog.report_list.setCurrentRow(0)
    assert dialog.report_view.toPlainText().strip()
    assert dialog.trace_combo.count() == 3
    assert dialog.trace_table.rowCount() > 0


def test_each_report_file_exists() -> None:
    from agent_project.consts import MILESTONE_REPORT_FILES

    for name in MILESTONE_REPORT_FILES:
        assert (project_root() / name).is_file(), name


# ---- scenarios and presenter in the window ----------------------------------


def test_scenarios_are_locked_while_features_are_off(make_window) -> None:
    window = make_window()
    window._open_milestones()
    dialog = window._milestones
    assert dialog.scenario_buttons["m1-loop"].isEnabled()
    assert not dialog.scenario_buttons["devices"].isEnabled()


def test_scenario_types_its_prompt_in_a_throwaway_workspace(make_window) -> None:
    window = make_window()
    window.run_scenario("m2-confirm")
    assert window._prompt.toPlainText() == "Delete the file /data/old-file.md."
    assert window._chat.scope.is_workspace
    data = Path(window._chat.scope.management_root) / "data"
    assert (data / "old-file.md").is_file()
    assert not window._chat.busy


def test_milestones_button_opens_the_panel(make_window) -> None:
    window = make_window()
    window._rail._milestones.click()
    assert window._milestones is not None and window._milestones.isVisible()


def test_scenario_click_reaches_the_window(make_window) -> None:
    window = make_window()
    window._open_milestones()
    window._milestones.scenario_buttons["m1-loop"].click()
    assert "printer paper" in window._prompt.toPlainText()


def test_presenter_scales_fonts_hides_chats_and_shows_hud(make_window) -> None:
    window = make_window()
    base = TOKENS.fonts.body
    window.toggle_presenter()
    assert TOKENS.fonts.body == round(base * 1.25)
    assert window._chat_list._presenter
    window._show_step(3, 0.0123)
    window._show_action(["x"], 4500, 0.0123)
    assert window._hud.text() == "step 3/12 \u00b7 4500 tokens \u00b7 $0.0123"
    assert not window._hud.isHidden()
    window.toggle_presenter()
    assert TOKENS.fonts.body == base
    assert window._hud.isHidden()


def test_presenter_lists_only_the_open_chat(make_window) -> None:
    window = make_window()
    panel = window._chat_list
    panel.set_chats(
        [{"id": "a", "title": "Private"}, {"id": "b", "title": "Open"}], "b"
    )
    panel.set_presenter(True)
    assert panel.chat_ids() == ["b"]
    panel.set_presenter(False)
    assert panel.chat_ids() == ["a", "b"]


def test_scale_fonts_scales_every_size() -> None:
    scaled = scale_fonts(FontSizes(), 2.0)
    assert (scaled.tiny, scaled.small, scaled.body, scaled.title) == (22, 24, 28, 52)


def _rag_file(tmp_path: Path, **extra: object) -> Path:
    data = {
        "questions": 13,
        "model_runs": 3,
        "prompt_tokens": 10,
        "completion_tokens": 4,
        "answerable": 9,
        "retrieval_hits": 8,
        "rules_answers": 11,
        "model_worst": 13,
        "second_search_ok": 3,
        "second_search_runs": 3,
        "cost_usd": 0.01,
    }
    data.update(extra)
    path = tmp_path / "rag.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_rag_latency_is_the_model_average_or_a_dash(tmp_path: Path) -> None:
    rows = load_result_rows(
        MILESTONE_RESULT_KIND_RAG, _rag_file(tmp_path, avg_latency_ms=2300)
    )
    assert rows[2].latency_ms == 2300
    assert [result_cells(row)[-1] for row in rows] == [
        MILESTONE_LATENCY_UNKNOWN,
        MILESTONE_LATENCY_UNKNOWN,
        "2300 ms",
        MILESTONE_LATENCY_UNKNOWN,
    ]
    missing = load_result_rows(MILESTONE_RESULT_KIND_RAG, _rag_file(tmp_path))
    assert all(result_cells(row)[-1] == MILESTONE_LATENCY_UNKNOWN for row in missing)


def test_errored_live_runs_are_left_out_of_the_latency_average(tmp_path: Path) -> None:
    path = tmp_path / "live.json"

    def write(runs: list[dict]) -> None:
        path.write_text(
            json.dumps({"cases": [{"id": "x", "kind": "k", "rows": runs}]}),
            encoding="utf-8",
        )

    write(
        [
            {"ok": True, "total_tokens": 10, "cost_usd": 0.1, "latency_ms": 4000},
            {
                "ok": False,
                "stop_reason": LIVE_STOP_ERROR,
                "total_tokens": 0,
                "cost_usd": 0.0,
                "latency_ms": 0,
            },
        ]
    )
    row = load_result_rows(MILESTONE_RESULT_KIND_LIVE, path)[0]
    assert row.latency_ms == 4000
    write(
        [
            {
                "ok": False,
                "stop_reason": LIVE_STOP_ERROR,
                "total_tokens": 0,
                "cost_usd": 0.0,
                "latency_ms": 0,
            }
        ]
    )
    failed = load_result_rows(MILESTONE_RESULT_KIND_LIVE, path)[0]
    assert failed.latency_ms is None
    assert result_cells(failed)[-1] == MILESTONE_LATENCY_UNKNOWN


def test_a_trace_line_without_latency_shows_a_dash(tmp_path: Path) -> None:
    path = tmp_path / "trace.jsonl"
    path.write_text(
        json.dumps({"event": "model", "payload": {}}) + "\n", encoding="utf-8"
    )
    row = load_trace_rows(path)[0]
    assert row.latency_ms is None
    assert trace_cells(row)[-1] == MILESTONE_LATENCY_UNKNOWN


def test_rag_baseline_rows_stay_neutral(qapp, tmp_path: Path, make_window) -> None:
    rows = load_result_rows(MILESTONE_RESULT_KIND_RAG, EVIDENCE / "rag-results.json")
    assert [row.baseline for row in rows] == [True, True, False, False]
    assert result_cells(rows[0])[3] == MILESTONE_PASS_BASELINE
    assert result_cells(rows[1])[3] == MILESTONE_PASS_BASELINE
    assert rows[0].expected and rows[0].got
    assert rows[1].expected and rows[1].got
    failing = ResultRow("answers, model", "13", "10", False, 1, 0.0, None)
    passing = ResultRow("answers, model", "13", "13", True, 1, 0.0, None)
    dialog = _dialog(make_window()._chat.settings, tmp_path)
    dialog.show_results([rows[0], failing, passing])
    colours = [dialog.results.item(index, 3).foreground().color() for index in range(3)]
    assert colours == [
        QColor(*TOKENS.text_muted),
        QColor(*TOKENS.danger),
        QColor(*TOKENS.success),
    ]
    dialog.deleteLater()
