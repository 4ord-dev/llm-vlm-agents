"""Dictation states, streaming levels, silence stop and the level rings."""

from __future__ import annotations

import sys
import threading
import time
import types

import numpy
import pytest
from PySide6.QtWidgets import QApplication

from agent_project import voice
from agent_project.consts import (
    VOICE_BLOCK_SECONDS,
    VOICE_MAX_SECONDS,
    VOICE_NO_SPEECH_SECONDS,
    VOICE_SILENCE_SECONDS,
    VOICE_SPEECH_RMS,
)
from agent_project.gui import motion, voice_control
from agent_project.gui.frame_clock import frame_clock
from agent_project.gui.mic_level import follow, loudness
from agent_project.voice import SilenceDetector, VoiceState

WAIT_S = 5.0
LOUD = 0.1
QUIET = 0.0
BLOCKS_PER_SECOND = round(1 / VOICE_BLOCK_SECONDS)


def _wait_for(condition) -> None:
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if condition():
            return
        time.sleep(0.005)
    raise AssertionError("timed out")


class FakeListener:
    """Records until told to stop; the script says what each block sounds like."""

    def __init__(self, blocks: list[float] | None = None, text: str = "spoken") -> None:
        self.blocks = blocks
        self.text = text
        self.warmed = 0
        self.warm_threads: list[int] = []
        self.transcribed: list = []

    def warm(self) -> None:
        self.warmed += 1
        self.warm_threads.append(threading.get_ident())

    def record(self, on_level, should_stop):
        count = 0
        while not should_stop():
            level = (
                self.blocks[count]
                if self.blocks and count < len(self.blocks)
                else QUIET
            )
            on_level(level)
            count += 1
            time.sleep(0.001)
        return numpy.zeros(count, "float32")

    def transcribe(self, audio) -> str:
        self.transcribed.append(audio)
        return self.text


@pytest.fixture
def control(qapp, monkeypatch):
    made = voice_control.VoiceControl()
    states: list[str] = []
    made.state_changed.connect(states.append)
    made.states = states
    return made


def _use(monkeypatch, listener) -> None:
    monkeypatch.setattr(voice_control, "make_listener", lambda: listener)


def test_a_click_while_listening_stops_now_and_transcribes(
    control, monkeypatch
) -> None:
    listener = FakeListener()
    _use(monkeypatch, listener)
    heard: list[str] = []
    control.heard.connect(heard.append)
    control.mic_button.click()
    assert control.state() == VoiceState.STARTING
    _wait_for(lambda: control.state() == VoiceState.LISTENING)
    control.mic_button.click()
    assert control.state() == VoiceState.STOPPING
    _wait_for(lambda: heard == ["spoken"])
    _wait_for(lambda: control.state() == VoiceState.IDLE)
    assert control.states == [
        "starting",
        "listening",
        "stopping",
        "transcribing",
        "idle",
    ]


def test_silence_after_speech_stops_by_itself(control, monkeypatch) -> None:
    speech = [LOUD] * 5
    listener = FakeListener(speech)
    _use(monkeypatch, listener)
    heard: list[str] = []
    control.heard.connect(heard.append)
    control.mic_button.click()
    _wait_for(lambda: heard == ["spoken"])
    assert len(listener.transcribed[0]) >= len(speech) + round(
        VOICE_SILENCE_SECONDS / VOICE_BLOCK_SECONDS
    )


def test_the_model_loads_once_off_the_main_thread(control, monkeypatch) -> None:
    listener = FakeListener()
    _use(monkeypatch, listener)
    control.prewarm()
    control.mic_button.click()
    _wait_for(lambda: control.state() == VoiceState.LISTENING)
    control.mic_button.click()
    _wait_for(lambda: control.state() == VoiceState.IDLE)
    assert threading.get_ident() not in listener.warm_threads
    assert listener.warmed >= 1


def test_a_missing_extra_is_an_error_state_with_a_message(control, monkeypatch) -> None:
    def missing():
        raise voice.VoiceUnavailable(voice.VOICE_STT_MISSING)

    monkeypatch.setattr(voice_control, "make_listener", missing)
    failures: list[str] = []
    control.failed.connect(failures.append)
    control.mic_button.click()
    _wait_for(lambda: control.state() == VoiceState.ERROR)
    assert failures and "uv sync --extra voice" in failures[0]


def test_cancelling_while_starting_returns_to_idle_without_transcribing(
    control, monkeypatch
) -> None:
    release = threading.Event()
    listener = FakeListener()
    original = listener.warm

    def slow_warm() -> None:
        release.wait(WAIT_S)
        original()

    listener.warm = slow_warm
    _use(monkeypatch, listener)
    control.mic_button.click()
    control.mic_button.click()
    release.set()
    _wait_for(lambda: control.state() == VoiceState.IDLE)
    assert listener.transcribed == []


def test_the_status_label_and_tooltips_follow_the_state(control, monkeypatch) -> None:
    _use(monkeypatch, FakeListener())
    assert control.status_label.isHidden()
    control.mic_button.click()
    assert not control.status_label.isHidden()
    assert "click to cancel" in control.mic_button.toolTip()
    _wait_for(lambda: control.state() == VoiceState.LISTENING)
    assert "click to stop" in control.mic_button.toolTip()
    control.mic_button.click()
    _wait_for(lambda: control.state() == VoiceState.IDLE)
    assert control.status_label.isHidden()


def test_silence_detector_rules() -> None:
    detector = SilenceDetector()
    heard = [detector.feed(LOUD, VOICE_BLOCK_SECONDS) for _ in range(10)]
    assert not any(heard)
    quiet_blocks = round(VOICE_SILENCE_SECONDS / VOICE_BLOCK_SECONDS) + 1
    assert any(detector.feed(QUIET, VOICE_BLOCK_SECONDS) for _ in range(quiet_blocks))
    silent = SilenceDetector()
    assert not silent.feed(QUIET, VOICE_NO_SPEECH_SECONDS - 1)
    assert silent.feed(QUIET, 1.0)
    capped = SilenceDetector(no_speech_s=1e9, silence_s=1e9)
    assert not capped.feed(VOICE_SPEECH_RMS, VOICE_MAX_SECONDS - 1)
    assert capped.feed(VOICE_SPEECH_RMS, 1.0)


def test_levels_attack_fast_and_release_slow() -> None:
    assert loudness(0.0) == 0.0 and loudness(1.0) == 1.0
    assert loudness(0.01) > 0.01
    step = VOICE_BLOCK_SECONDS
    rising = follow(0.0, 1.0, step)
    falling = 1.0 - follow(1.0, 0.0, step)
    assert rising > falling


def test_reduced_motion_shows_a_static_ring_and_no_clock(qapp, make_window) -> None:
    window = make_window()
    window.show()
    overlay = window._composer.mic_level
    before = frame_clock().listeners()
    window._voice._apply_state(VoiceState.LISTENING.value)
    assert overlay.isVisible() and frame_clock().listeners() == before
    window._voice._apply_state(VoiceState.IDLE.value)
    assert not overlay.isVisible()


def test_the_rings_run_only_while_listening(qapp, make_window) -> None:
    motion.set_enabled(True)
    try:
        _rings_run_only_while_listening(make_window)
    finally:
        motion.set_enabled(False)


def _rings_run_only_while_listening(make_window) -> None:
    window = make_window()
    window.resize(1180, 800)
    window.show()
    QApplication.processEvents()
    overlay = window._composer.mic_level
    before = frame_clock().listeners()
    assert not overlay.isVisible()
    window._voice._apply_state(VoiceState.LISTENING.value)
    assert overlay.isVisible() and overlay.is_running()
    assert window._composer.rect().contains(overlay.geometry())
    window._voice.level_changed.emit(LOUD)
    _wait_for(lambda: overlay.level() > 0)
    window._voice._apply_state(VoiceState.TRANSCRIBING.value)
    assert not overlay.isVisible()
    assert frame_clock().listeners() == before


def test_whisper_streams_blocks_from_an_input_stream(monkeypatch) -> None:
    loads: list[str] = []

    class FakeStream:
        def __init__(self, **_kwargs) -> None:
            self.reads = 0

        def __enter__(self):
            return self

        def __exit__(self, *_exc) -> None:
            return None

        def read(self, frames):
            self.reads += 1
            return numpy.full((frames, 1), 0.1, "float32"), False

    fake_sd = types.SimpleNamespace(InputStream=FakeStream)

    class FakeModel:
        def __init__(self, name, **_kwargs) -> None:
            loads.append(name)

    fake_whisper = types.SimpleNamespace(WhisperModel=FakeModel)
    monkeypatch.setitem(sys.modules, "sounddevice", fake_sd)
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_whisper)
    listener = voice.WhisperListener()
    levels: list[float] = []
    listener.warm()
    listener.warm()
    assert len(loads) == 1
    stops = iter([False, False, False, True])
    audio = listener.record(levels.append, lambda: next(stops))
    assert len(levels) == 3 and all(abs(level - 0.1) < 1e-4 for level in levels)
    assert len(audio) == 3 * int(voice.VOICE_SAMPLE_RATE * VOICE_BLOCK_SECONDS)
    assert BLOCKS_PER_SECOND > 0
