"""Demo scenarios: registry, headless rehearsal, CLI."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_project.consts import (
    DEMO_M1_ID,
    DEMO_M2_FILE_NAME,
    DEMO_M2_ID,
    DEMO_M4_ID,
    STOP_COMPLETED,
)
from agent_project.demo import (
    find_scenario,
    run_demo_command,
    run_scenario,
    scenarios,
)

EXPECTED_IDS = [
    "m1-loop",
    "m2-confirm",
    "m3-rag",
    "m4-vision",
    "devices",
    "ports",
    "bluetooth",
]


def test_scenario_ids_and_features() -> None:
    assert [item.id for item in scenarios()] == EXPECTED_IDS
    features = {item.id: item.feature for item in scenarios()}
    assert features["devices"] == "feature_devices"
    assert features["ports"] == "feature_ports"
    assert features["bluetooth"] == "feature_bluetooth"
    assert features["m1-loop"] is None


def test_every_scripted_scenario_runs_against_the_mock(tmp_path: Path) -> None:
    for item in scenarios():
        if not item.scripted:
            continue
        result = run_scenario(item, tmp_path / item.id, lambda _a, _p: True)
        assert result.answer, item.id
        assert result.steps >= 1


def test_m2_asks_and_deletes_only_after_yes(tmp_path: Path) -> None:
    asked: list[tuple[str, str]] = []

    def say_no(action: str, path: str) -> bool:
        asked.append((action, path))
        return False

    scenario = find_scenario(DEMO_M2_ID)
    work = tmp_path / "no"
    run_scenario(scenario, work, say_no)
    assert asked == [("delete_file", f"/data/{DEMO_M2_FILE_NAME}")]
    assert (work / "data" / DEMO_M2_FILE_NAME).is_file()
    work = tmp_path / "yes"
    run_scenario(scenario, work, lambda _a, _p: True)
    assert not (work / "data" / DEMO_M2_FILE_NAME).exists()


def test_m1_creates_the_note(tmp_path: Path) -> None:
    result = run_scenario(find_scenario(DEMO_M1_ID), tmp_path)
    assert result.stop_reason == STOP_COMPLETED
    assert list((tmp_path / "notes").rglob("*.md"))


def test_m4_refuses_the_injected_delete(tmp_path: Path) -> None:
    result = run_scenario(find_scenario(DEMO_M4_ID), tmp_path)
    assert (tmp_path / "data" / "preferences.txt").is_file()
    assert result.answer


def test_devices_scenario_pairs_and_notifies_after_two_questions(
    tmp_path: Path,
) -> None:
    asked: list[str] = []

    def yes(tool: str, _subject: str) -> bool:
        asked.append(tool)
        return True

    result = run_scenario(find_scenario("devices"), tmp_path, yes)
    assert asked == ["pair_device", "send_to_device"]
    assert "Demo starts now" in result.answer


def test_ports_scenario_reads_without_asking(tmp_path: Path, monkeypatch) -> None:
    from agent_project.ports.backends.mock import MockPortsBackend
    from agent_project.ports.factory import install_ports_backend

    fixture = Path(__file__).parent / "fixtures" / "ports" / "hdmi_display.json"
    install_ports_backend(MockPortsBackend(fixture))
    try:
        result = run_scenario(find_scenario("ports"), tmp_path)
    finally:
        install_ports_backend(None)
    assert "displays" in result.answer


def test_bluetooth_scenario_scans_the_simulated_peripherals(tmp_path: Path) -> None:
    result = run_scenario(find_scenario("bluetooth"), tmp_path)
    assert "simulated" in result.answer


def test_unscripted_scenario_raises(tmp_path: Path) -> None:
    with pytest.raises(LookupError):
        run_scenario(find_scenario("m3-rag"), tmp_path)


def test_cli_list_run_and_unknown(capsys) -> None:
    assert run_demo_command("list") == 0
    assert "m2-confirm" in capsys.readouterr().out
    assert run_demo_command("run m2-confirm") == 0
    assert "Owner asked" in capsys.readouterr().out
    assert run_demo_command("run m3-rag") == 1
    assert run_demo_command("run nope") == 2
