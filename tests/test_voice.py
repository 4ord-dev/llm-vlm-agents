"""Optional voice: engines are faked, nothing records or speaks for real."""

import asyncio
import os
import subprocess
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from agent_project import tui as tui_module  # noqa: E402
from agent_project import voice  # noqa: E402
from agent_project.consts import AGENTIC_HOME_ENV, VOICE_MAX_SPEAK_CHARS  # noqa: E402
from agent_project.gui import voice_control  # noqa: E402
from agent_project.gui.app import AgenticWindow  # noqa: E402
from agent_project.llm import MockClient  # noqa: E402
from agent_project.tui import DeskApp  # noqa: E402

_WAIT_S = 5.0
_ATTEMPTS = 300
_PAUSE_S = 0.02


class FakeSpeaker:
    def __init__(self) -> None:
        self.spoken: list[str] = []
        self.stopped = 0

    def speak(self, text: str) -> None:
        if text:
            self.spoken.append(text)

    def stop(self) -> None:
        self.stopped += 1


def test_clean_for_speech_drops_markdown_paths_and_citations() -> None:
    text = "**Hi** `there` see /data/inbox.md [equipment.md] now"
    assert voice.clean_for_speech(text) == "Hi there see now"
    assert len(voice.clean_for_speech("x" * 5000)) == VOICE_MAX_SPEAK_CHARS


def test_say_speaker_runs_a_child_process_and_stops_it(monkeypatch) -> None:
    calls: list[list[str]] = []

    class Process:
        terminated = False

        def poll(self):
            return None

        def terminate(self) -> None:
            Process.terminated = True

    def popen(argv, **_kwargs):
        calls.append(argv)
        return Process()

    monkeypatch.setattr(subprocess, "Popen", popen)
    speaker = voice.SaySpeaker("/usr/bin/say")
    speaker.speak("**Hello** /data/x.md")
    assert calls == [["/usr/bin/say", "--", "Hello"]]
    speaker.stop()
    assert Process.terminated


def test_no_engine_gives_a_clear_error(monkeypatch) -> None:
    monkeypatch.setattr(voice.shutil, "which", lambda _name: None)
    monkeypatch.setitem(__import__("sys").modules, "pyttsx3", None)
    speaker = voice.make_speaker()
    with pytest.raises(voice.VoiceUnavailable, match="speech engine"):
        speaker.speak("hello")


def test_whisper_loads_cpu_int8_and_mps_falls_back(monkeypatch, caplog) -> None:
    import logging
    import sys
    from types import ModuleType

    from agent_project.consts import (
        VOICE_WHISPER_COMPUTE,
        VOICE_WHISPER_DEVICE,
        VOICE_WHISPER_DEVICE_ENV,
        VOICE_WHISPER_MODEL,
        VOICE_WHISPER_MPS_COMPUTE,
        VOICE_WHISPER_MPS_DEVICE,
    )

    calls: list[dict] = []

    class FakeModel:
        def __init__(self, name: str, **kwargs) -> None:
            calls.append({"name": name, **kwargs})
            if kwargs.get("device") == VOICE_WHISPER_MPS_DEVICE:
                raise RuntimeError("no mps")

    faster = ModuleType("faster_whisper")
    faster.WhisperModel = FakeModel
    monkeypatch.setitem(sys.modules, "faster_whisper", faster)
    monkeypatch.setitem(sys.modules, "sounddevice", ModuleType("sounddevice"))
    monkeypatch.delenv(VOICE_WHISPER_DEVICE_ENV, raising=False)

    voice.WhisperListener().warm()
    assert calls == [
        {
            "name": VOICE_WHISPER_MODEL,
            "device": VOICE_WHISPER_DEVICE,
            "compute_type": VOICE_WHISPER_COMPUTE,
        }
    ]

    calls.clear()
    monkeypatch.setenv(VOICE_WHISPER_DEVICE_ENV, VOICE_WHISPER_MPS_DEVICE)
    with caplog.at_level(logging.WARNING):
        voice.WhisperListener().warm()
    assert calls[0]["device"] == VOICE_WHISPER_MPS_DEVICE
    assert calls[0]["compute_type"] == VOICE_WHISPER_MPS_COMPUTE
    assert calls[1]["device"] == VOICE_WHISPER_DEVICE
    assert calls[1]["compute_type"] == VOICE_WHISPER_COMPUTE
    assert sum("mps failed" in record.message for record in caplog.records) == 1


def test_listener_without_the_extra_is_unavailable(monkeypatch) -> None:
    import sys

    monkeypatch.setitem(sys.modules, "sounddevice", None)
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    with pytest.raises(voice.VoiceUnavailable, match="uv sync --extra voice"):
        voice.make_listener()


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _wait_for(qapp, condition) -> None:
    deadline = time.monotonic() + _WAIT_S
    while time.monotonic() < deadline:
        qapp.processEvents()
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("timed out")


@pytest.fixture
def window(qapp, tmp_path: Path, monkeypatch):
    monkeypatch.setenv(AGENTIC_HOME_ENV, str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    made = AgenticWindow()
    yield made
    made.close()


def test_gui_speaks_answers_only_when_switched_on(qapp, window, monkeypatch) -> None:
    fake = FakeSpeaker()
    monkeypatch.setattr(voice_control, "make_speaker", lambda: fake)
    window._chat._client = MockClient([{"text": "First."}, {"text": "Second."}])

    window._prompt.setText("one")
    window._send()
    _wait_for(
        qapp,
        lambda: not window._chat.busy
        and window._chat.session["turns"]
        and window._chat.session["turns"][-1].get("answer"),
    )
    assert fake.spoken == []

    window._voice.speak_action.setChecked(True)
    window._prompt.setText("two")
    window._send()
    _wait_for(qapp, lambda: fake.spoken)
    assert fake.spoken == ["Second."]


def test_gui_toggle_reverts_when_no_engine(qapp, window, monkeypatch) -> None:
    monkeypatch.setattr(
        voice_control, "make_speaker", lambda: voice.UnavailableSpeaker()
    )
    window._voice.speak_action.setChecked(True)
    assert not window._voice.speak_action.isChecked()
    assert "speech engine" in window._toast.text()


def test_gui_mic_inserts_transcript_or_reports_missing_extra(
    qapp, window, monkeypatch
) -> None:
    class Heard:
        def warm(self) -> None:
            return None

        def record(self, on_level, should_stop):
            on_level(0.0)
            return "audio"

        def transcribe(self, audio) -> str:
            return "hello there"

    monkeypatch.setattr(voice_control, "make_listener", lambda: Heard())
    window._voice.mic_button.click()
    _wait_for(qapp, lambda: window._prompt.toPlainText() == "hello there")
    _wait_for(qapp, lambda: window._voice.state() == voice.VoiceState.IDLE)

    def missing():
        raise voice.VoiceUnavailable("Speech input is not installed.")

    window._voice._listener = None
    monkeypatch.setattr(voice_control, "make_listener", missing)
    window._voice.mic_button.click()
    _wait_for(qapp, lambda: "not installed" in window._toast.text())
    _wait_for(qapp, lambda: window._voice.state() == voice.VoiceState.ERROR)


def test_tui_speak_command_toggles_and_speaks(tmp_path: Path, monkeypatch) -> None:
    fake = FakeSpeaker()
    monkeypatch.setattr(tui_module, "make_speaker", lambda: fake)
    app = DeskApp(chats_root=tmp_path)

    async def until(pilot, condition) -> None:
        for _ in range(_ATTEMPTS):
            await asyncio.sleep(_PAUSE_S)
            await pilot.pause()
            if condition():
                return
        raise AssertionError("timed out")

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            app._chat._client = MockClient([{"text": "Spoken answer."}])
            await pilot.click("#goal")
            await pilot.press(*"/speak", "enter")
            await until(pilot, lambda: app._speaker is fake)
            await pilot.press(*"hi", "enter")
            await until(pilot, lambda: fake.spoken)
            assert fake.spoken == ["Spoken answer."]
            await pilot.press(*"/speak", "enter")
            await until(pilot, lambda: app._speaker is None)
            assert fake.stopped >= 1

    asyncio.run(scenario())
