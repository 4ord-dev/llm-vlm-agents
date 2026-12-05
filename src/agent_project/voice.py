"""Optional voice: speak answers (macOS `say` or pyttsx3), listen via Whisper.

Everything here is off by default and degrades to a clear `VoiceUnavailable`.
No audio is written to disk.
"""

import re
import shutil
import subprocess
import threading
from typing import Protocol

from agent_project.consts import (
    VOICE_LISTEN_SECONDS,
    VOICE_MAX_SPEAK_CHARS,
    VOICE_SAMPLE_RATE,
    VOICE_SAY_PROGRAM,
    VOICE_STT_MISSING,
    VOICE_TTS_MISSING,
    VOICE_WHISPER_MODEL,
)

_MARKDOWN = re.compile(r"[*_`#>|]+")
_CITATION = re.compile(r"\[[A-Za-z0-9_.-]+\.md\]")
_PATH = re.compile(r"(?<!\w)/(?:data|notes|corpus)/[^\s,;]+")
_SPACES = re.compile(r"\s+")


class VoiceUnavailable(RuntimeError):
    """The engine or an optional dependency is missing. The message says what."""


class Speaker(Protocol):
    """Speak text without blocking the UI."""

    def speak(self, text: str) -> None: ...

    def stop(self) -> None: ...


class Listener(Protocol):
    """Record from the microphone and return the transcript."""

    def listen(self, seconds: float = VOICE_LISTEN_SECONDS) -> str: ...


def clean_for_speech(text: str) -> str:
    """Drop markdown, citation marks and file paths; cap the length."""
    text = _CITATION.sub(" ", text)
    text = _PATH.sub(" ", text)
    text = _MARKDOWN.sub(" ", text)
    return _SPACES.sub(" ", text).strip()[:VOICE_MAX_SPEAK_CHARS]


class SaySpeaker:
    """macOS `say`. Runs as a child process that stop() can end."""

    def __init__(self, program: str) -> None:
        self._program = program
        self._process: subprocess.Popen[bytes] | None = None

    def speak(self, text: str) -> None:
        self.stop()
        spoken = clean_for_speech(text)
        if not spoken:
            return
        self._process = subprocess.Popen(
            [self._program, "--", spoken],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def stop(self) -> None:
        process, self._process = self._process, None
        if process is not None and process.poll() is None:
            process.terminate()


class Pyttsx3Speaker:
    """Cross-platform fallback. Speech runs on a daemon thread."""

    def __init__(self, module) -> None:
        self._module = module

    def speak(self, text: str) -> None:
        spoken = clean_for_speech(text)
        if spoken:
            threading.Thread(target=self._say, args=(spoken,), daemon=True).start()

    def _say(self, spoken: str) -> None:
        engine = self._module.init()
        engine.say(spoken)
        engine.runAndWait()

    def stop(self) -> None:
        return None


class UnavailableSpeaker:
    """Raises a clear message instead of staying silent."""

    def speak(self, text: str) -> None:
        raise VoiceUnavailable(VOICE_TTS_MISSING)

    def stop(self) -> None:
        return None


def make_speaker() -> Speaker:
    """`say` if present, else pyttsx3 if importable, else an unavailable stub."""
    program = shutil.which(VOICE_SAY_PROGRAM)
    if program:
        return SaySpeaker(program)
    try:
        import pyttsx3
    except ImportError:
        return UnavailableSpeaker()
    return Pyttsx3Speaker(pyttsx3)


class WhisperListener:
    """Local speech-to-text through faster-whisper and sounddevice."""

    def __init__(self) -> None:
        try:
            import sounddevice
            from faster_whisper import WhisperModel
        except ImportError as error:
            raise VoiceUnavailable(VOICE_STT_MISSING) from error
        self._sounddevice = sounddevice
        self._model = WhisperModel(VOICE_WHISPER_MODEL)

    def listen(self, seconds: float = VOICE_LISTEN_SECONDS) -> str:
        frames = int(seconds * VOICE_SAMPLE_RATE)
        audio = self._sounddevice.rec(
            frames, samplerate=VOICE_SAMPLE_RATE, channels=1, dtype="float32"
        )
        self._sounddevice.wait()
        segments, _info = self._model.transcribe(audio[:, 0])
        return " ".join(segment.text.strip() for segment in segments).strip()


def make_listener() -> Listener:
    """Raises VoiceUnavailable when the voice extra is not installed."""
    return WhisperListener()
