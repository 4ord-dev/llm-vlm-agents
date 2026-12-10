"""Optional voice: speak answers (macOS `say` or pyttsx3), listen via Whisper.

Everything here is off by default and degrades to a clear `VoiceUnavailable`.
No audio is written to disk.
"""

import logging
import os
import re
import shutil
import subprocess
import threading
from collections.abc import Callable
from enum import StrEnum
from typing import Any, Protocol

from agent_project.consts import (
    VOICE_BLOCK_SECONDS,
    VOICE_MAX_SECONDS,
    VOICE_MAX_SPEAK_CHARS,
    VOICE_NO_SPEECH_SECONDS,
    VOICE_SAMPLE_RATE,
    VOICE_SAY_PROGRAM,
    VOICE_SILENCE_SECONDS,
    VOICE_SPEECH_RMS,
    VOICE_STT_MISSING,
    VOICE_TTS_MISSING,
    VOICE_WHISPER_COMPUTE,
    VOICE_WHISPER_DEVICE,
    VOICE_WHISPER_DEVICE_ENV,
    VOICE_WHISPER_MODEL,
    VOICE_WHISPER_MPS_COMPUTE,
    VOICE_WHISPER_MPS_DEVICE,
)

logger = logging.getLogger(__name__)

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


class VoiceState(StrEnum):
    """Where dictation is: what the mic button and its rings show."""

    IDLE = "idle"
    STARTING = "starting"
    LISTENING = "listening"
    STOPPING = "stopping"
    TRANSCRIBING = "transcribing"
    ERROR = "error"


class SilenceDetector:
    """Decides when to stop recording: after silence following speech, or on a cap."""

    def __init__(
        self,
        speech_rms: float = VOICE_SPEECH_RMS,
        silence_s: float = VOICE_SILENCE_SECONDS,
        no_speech_s: float = VOICE_NO_SPEECH_SECONDS,
        max_s: float = VOICE_MAX_SECONDS,
    ) -> None:
        self._speech_rms = speech_rms
        self._silence_s = silence_s
        self._no_speech_s = no_speech_s
        self._max_s = max_s
        self._heard_speech = False
        self._quiet_s = 0.0
        self._total_s = 0.0

    def feed(self, rms: float, seconds: float) -> bool:
        """True when recording should stop after this block of `seconds`."""
        self._total_s += seconds
        if rms >= self._speech_rms:
            self._heard_speech = True
            self._quiet_s = 0.0
        else:
            self._quiet_s += seconds
        if self._total_s >= self._max_s:
            return True
        limit = self._silence_s if self._heard_speech else self._no_speech_s
        return self._quiet_s >= limit


class Listener(Protocol):
    """Warm up once, record with live levels, then turn the audio into text."""

    def warm(self) -> None: ...

    def record(
        self, on_level: Callable[[float], None], should_stop: Callable[[], bool]
    ) -> Any: ...

    def transcribe(self, audio: Any) -> str: ...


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
    """Local speech-to-text: sounddevice streams audio, faster-whisper transcribes."""

    def __init__(self) -> None:
        try:
            import sounddevice
            from faster_whisper import WhisperModel
        except ImportError as error:
            raise VoiceUnavailable(VOICE_STT_MISSING) from error
        self._sounddevice = sounddevice
        self._model_class = WhisperModel
        self._model: Any | None = None
        self._lock = threading.Lock()

    def warm(self) -> None:
        """Load the model once (safe to call from several threads)."""
        with self._lock:
            if self._model is None:
                self._model = self._load_model()

    def _load_model(self) -> Any:
        """cpu/int8 by default. AGENTIC_WHISPER_DEVICE=mps tries float16, then cpu."""
        if os.environ.get(VOICE_WHISPER_DEVICE_ENV) == VOICE_WHISPER_MPS_DEVICE:
            try:
                return self._model_class(
                    VOICE_WHISPER_MODEL,
                    device=VOICE_WHISPER_MPS_DEVICE,
                    compute_type=VOICE_WHISPER_MPS_COMPUTE,
                )
            except Exception:
                logger.warning("whisper mps failed; using cpu int8")
        return self._model_class(
            VOICE_WHISPER_MODEL,
            device=VOICE_WHISPER_DEVICE,
            compute_type=VOICE_WHISPER_COMPUTE,
        )

    def record(
        self, on_level: Callable[[float], None], should_stop: Callable[[], bool]
    ) -> Any:
        """Read 30 ms blocks until `should_stop`, reporting the RMS of each."""
        import numpy

        block = int(VOICE_SAMPLE_RATE * VOICE_BLOCK_SECONDS)
        chunks = []
        with self._sounddevice.InputStream(
            samplerate=VOICE_SAMPLE_RATE, channels=1, dtype="float32"
        ) as stream:
            while not should_stop():
                data, _overflowed = stream.read(block)
                chunks.append(numpy.array(data[:, 0], copy=True))
                on_level(float(numpy.sqrt(numpy.mean(numpy.square(chunks[-1])))))
        return numpy.concatenate(chunks) if chunks else numpy.zeros(0, "float32")

    def transcribe(self, audio: Any) -> str:
        self.warm()
        segments, _info = self._model.transcribe(audio)
        return " ".join(segment.text.strip() for segment in segments).strip()


def make_listener() -> Listener:
    """Raises VoiceUnavailable when the voice extra is not installed."""
    return WhisperListener()
