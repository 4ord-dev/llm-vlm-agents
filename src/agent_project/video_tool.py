"""extract_frames: sample stills from a video with ffmpeg, then use inspect_image."""

import shutil
import subprocess
from pathlib import Path

from agent_project.consts import (
    FFMPEG_MISSING_MESSAGE,
    SHELL_LOCALE,
    SHELL_PATH,
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
    STATUS_TIMEOUT,
    STATUS_UNSUPPORTED,
    VIDEO_FRAME_NAME,
    VIDEO_FRAMES_SUFFIX,
    VIDEO_SUFFIXES,
    VIDEO_TOOL_TIMEOUT_S,
)
from agent_project.mounts import Store, StorePathError
from agent_project.results import ToolObservation, observation

_FRAME_GLOB = "frame-*.jpg"


def _run(argv: list[str], cwd: Path) -> subprocess.CompletedProcess[bytes]:
    env = {"PATH": SHELL_PATH, "LC_ALL": SHELL_LOCALE, "HOME": str(cwd)}
    return subprocess.run(
        argv,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=VIDEO_TOOL_TIMEOUT_S,
        check=False,
    )


def _frame_rate(ffprobe: str | None, video: Path, count: int) -> str:
    """Frames per second that spreads `count` frames over the clip."""
    if ffprobe is None:
        return "1"
    probe = _run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            str(video),
        ],
        video.parent,
    )
    try:
        duration = float(probe.stdout.decode().strip())
    except ValueError:
        return "1"
    if duration <= 0:
        return "1"
    return f"{count / duration:.6f}"


def extract_frames(store: Store, path: str, count: int) -> ToolObservation:
    """Save up to `count` frames next to the video and list their virtual paths."""
    virtual, video = store.resolve(path)
    if not video.is_file():
        return observation(STATUS_NOT_FOUND, f"{virtual} is not a file.")
    if video.suffix.lower() not in VIDEO_SUFFIXES:
        return observation(STATUS_INVALID, f"{virtual} is not a video file.")
    ffmpeg = shutil.which("ffmpeg", path=SHELL_PATH)
    if ffmpeg is None:
        return observation(STATUS_UNSUPPORTED, FFMPEG_MISSING_MESSAGE)

    parent, _slash, name = virtual.rpartition("/")
    folder_virtual = f"{parent}/{Path(name).stem}{VIDEO_FRAMES_SUFFIX}"
    try:
        _resolved, folder = store.resolve(folder_virtual)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error))
    folder.mkdir(exist_ok=True)
    for old in folder.glob(_FRAME_GLOB):
        old.unlink()

    rate = _frame_rate(shutil.which("ffprobe", path=SHELL_PATH), video, count)
    argv = [
        ffmpeg,
        "-nostdin",
        "-v",
        "error",
        "-i",
        str(video),
        "-vf",
        f"fps={rate}",
        "-frames:v",
        str(count),
        str(folder / VIDEO_FRAME_NAME),
    ]
    try:
        _run(argv, folder)
    except subprocess.TimeoutExpired:
        return observation(
            STATUS_TIMEOUT, f"ffmpeg ran longer than {VIDEO_TOOL_TIMEOUT_S} s."
        )
    except OSError as error:
        return observation(STATUS_INVALID, f"Could not start ffmpeg: {error.strerror}.")
    frames = sorted(folder.glob(_FRAME_GLOB))
    if not frames:
        return observation(STATUS_INVALID, f"No frames could be read from {virtual}.")
    listed = [f"{folder_virtual}/{frame.name}" for frame in frames[:count]]
    return observation(
        STATUS_OK,
        "Frames saved. Call inspect_image on each one you need.",
        virtual_path=listed[0],
        frames=listed,
    )
