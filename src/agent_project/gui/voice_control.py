"""Optional voice for the window: a mic button and a speak-answers toggle."""

from __future__ import annotations

import os
import sys
import threading
import time

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QLabel

from agent_project.consts import (
    GUI_DEBUG_VOICE_ENV,
    VOICE_BLOCK_SECONDS,
    VOICE_STATUS_TEXT,
    VOICE_TIPS,
)
from agent_project.gui.animated_button import AnimatedButton
from agent_project.gui.icons import set_button_icon
from agent_project.voice import (
    Listener,
    SilenceDetector,
    Speaker,
    VoiceState,
    VoiceUnavailable,
    make_listener,
    make_speaker,
)

_SPEAK_LABEL = "Speak answers"
MS_PER_S = 1000


class VoiceControl(QObject):
    """Off by default. Engines load on first use and fail with a clear message."""

    heard = Signal(str)
    failed = Signal(str)
    state_changed = Signal(str)
    level_changed = Signal(float)
    _state_requested = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._speaker: Speaker | None = None
        self._listener: Listener | None = None
        self._state = VoiceState.IDLE
        self._listener_lock = threading.Lock()
        self._stop = threading.Event()
        self._cancelled = threading.Event()
        self._clicked_at = 0.0
        self.status_label = QLabel()
        self.status_label.setObjectName("hint")
        self.status_label.hide()
        self.speak_action = QAction(_SPEAK_LABEL, self)
        self.speak_action.setCheckable(True)
        self.speak_action.toggled.connect(self._speak_toggled)
        self.mic_button = AnimatedButton()
        set_button_icon(self.mic_button, "mic")
        self.mic_button.setToolTip(VOICE_TIPS["idle"])
        self.mic_button.setAccessibleName(VOICE_TIPS["idle"])
        self.mic_button.clicked.connect(self.toggle)
        self._state_requested.connect(self._apply_state)

    def _speak_toggled(self, on: bool) -> None:
        if on and self._ensure_speaker() is None:
            self.speak_action.setChecked(False)
            return
        if not on and self._speaker is not None:
            self._speaker.stop()

    def _ensure_speaker(self) -> Speaker | None:
        if self._speaker is None:
            self._speaker = make_speaker()
        try:
            self._speaker.speak("")
        except VoiceUnavailable as error:
            self._speaker = None
            self.failed.emit(str(error))
            return None
        return self._speaker

    def speak_answer(self, text: str) -> None:
        """Speak only when the owner switched it on."""
        if not self.speak_action.isChecked() or self._speaker is None:
            return
        try:
            self._speaker.speak(text)
        except VoiceUnavailable as error:
            self.failed.emit(str(error))

    def prewarm(self) -> None:
        """Load the audio stack and the model in the background, before the click."""
        threading.Thread(target=self._prewarm_worker, daemon=True).start()

    def _prewarm_worker(self) -> None:
        try:
            self._ready_listener()
        except VoiceUnavailable:
            return  # the first click reports it with a toast
        except Exception as error:  # noqa: BLE001 - never break the window
            _debug(f"prewarm failed: {error}")

    def _ready_listener(self) -> Listener:
        """The listener with its model loaded; built and warmed once."""
        with self._listener_lock:
            if self._listener is None:
                self._listener = make_listener()
            self._listener.warm()
            return self._listener

    def state(self) -> VoiceState:
        return self._state

    def _apply_state(self, value: str) -> None:
        state = VoiceState(value)
        if state == self._state:
            return
        self._state = state
        icon = "mic-active" if state != VoiceState.IDLE else "mic"
        set_button_icon(self.mic_button, icon)
        tip = VOICE_TIPS[state.value]
        self.mic_button.setToolTip(tip)
        self.mic_button.setAccessibleName(tip)
        text = VOICE_STATUS_TEXT.get(state.value, "")
        self.status_label.setText(text)
        self.status_label.setVisible(bool(text))
        self.state_changed.emit(state.value)

    def toggle(self) -> None:
        """Start dictation; a click while it runs stops it now."""
        if self._state == VoiceState.LISTENING:
            self._clicked_at = time.perf_counter()
            self._stop.set()
            self._apply_state(VoiceState.STOPPING.value)
            return
        if self._state == VoiceState.STARTING:
            self._cancelled.set()
            self._stop.set()
            return
        if self._state in (VoiceState.STOPPING, VoiceState.TRANSCRIBING):
            return
        self._stop.clear()
        self._cancelled.clear()
        self._clicked_at = time.perf_counter()
        self._apply_state(VoiceState.STARTING.value)
        threading.Thread(target=self._session, daemon=True).start()

    def _session(self) -> None:
        try:
            listener = self._ready_listener()
            if self._cancelled.is_set():
                self._state_requested.emit(VoiceState.IDLE.value)
                return
            self._state_requested.emit(VoiceState.LISTENING.value)
            _debug(f"click -> listening {self._since_click():.0f} ms")
            audio = self._record(listener)
            if self._cancelled.is_set():
                self._state_requested.emit(VoiceState.IDLE.value)
                return
            self._state_requested.emit(VoiceState.TRANSCRIBING.value)
            _debug(f"stop -> transcribing {self._since_click():.0f} ms")
            text = listener.transcribe(audio)
        except VoiceUnavailable as error:
            self._fail(str(error))
        except Exception as error:  # noqa: BLE001 - audio stacks raise many types
            self._fail(f"Speech input failed: {error}")
        else:
            self.heard.emit(text)
            self._state_requested.emit(VoiceState.IDLE.value)
        finally:
            self.level_changed.emit(0.0)

    def _record(self, listener: Listener):
        detector = SilenceDetector()

        def on_level(rms: float) -> None:
            self.level_changed.emit(rms)
            if detector.feed(rms, VOICE_BLOCK_SECONDS):
                self._stop.set()

        return listener.record(on_level, self._stop.is_set)

    def _since_click(self) -> float:
        return (time.perf_counter() - self._clicked_at) * MS_PER_S

    def _fail(self, message: str) -> None:
        self.failed.emit(message)
        self._state_requested.emit(VoiceState.ERROR.value)


def _debug(message: str) -> None:
    if os.environ.get(GUI_DEBUG_VOICE_ENV):
        print(f"[voice] {message}", file=sys.stderr, flush=True)
