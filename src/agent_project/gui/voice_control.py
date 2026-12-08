"""Optional voice for the window: a mic button and a speak-answers toggle."""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction

from agent_project.consts import (
    GUI_MIC_TIP,
    VOICE_LISTEN_SECONDS,
)
from agent_project.gui.animated_button import AnimatedButton
from agent_project.gui.icons import set_button_icon
from agent_project.voice import (
    Listener,
    Speaker,
    VoiceUnavailable,
    make_listener,
    make_speaker,
)

_SPEAK_LABEL = "Speak answers"


class VoiceControl(QObject):
    """Off by default. Engines load on first use and fail with a clear message."""

    heard = Signal(str)
    failed = Signal(str)
    _finished = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._speaker: Speaker | None = None
        self._listener: Listener | None = None
        self._listening = False
        self.speak_action = QAction(_SPEAK_LABEL, self)
        self.speak_action.setCheckable(True)
        self.speak_action.toggled.connect(self._speak_toggled)
        self.mic_button = AnimatedButton()
        set_button_icon(self.mic_button, "mic")
        self.mic_button.setToolTip(GUI_MIC_TIP)
        self.mic_button.setAccessibleName(GUI_MIC_TIP)
        self.mic_button.clicked.connect(self.listen)
        self._finished.connect(self._mic_idle)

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

    def listen(self) -> None:
        """Record on a worker thread and emit the transcript."""
        if self._listening:
            return
        self._listening = True
        set_button_icon(self.mic_button, "mic-active")
        threading.Thread(target=self._listen_worker, daemon=True).start()

    def _listen_worker(self) -> None:
        try:
            if self._listener is None:
                self._listener = make_listener()
            text = self._listener.listen(VOICE_LISTEN_SECONDS)
        except VoiceUnavailable as error:
            self.failed.emit(str(error))
        except Exception as error:  # noqa: BLE001 - audio stacks raise many types
            self.failed.emit(f"Speech input failed: {error}")
        else:
            self.heard.emit(text)
        finally:
            self._finished.emit()

    def _mic_idle(self) -> None:
        self._listening = False
        set_button_icon(self.mic_button, "mic")
