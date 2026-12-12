"""extract_frames: sample stills from a video with ffmpeg, then use inspect_image."""

import subprocess
from pathlib import Path

from agent_project.consts import (
    DEFAULT_FRAME_RATE,
    FRAMES_DETAIL_EMPTY,
    FRAMES_DETAIL_MISSING,
    FRAMES_OWNER,
    FRAMES_UNAVAILABLE,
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
from agent_project.ffmpeg_path import ffmpeg_exe
from agent_project.mounts import Store, StorePathError
from agent_project.results import ToolObservation, observation

_FRAME_GLOB = "frame-*.jpg"


def _unavailable(detail: str) -> ToolObservation:
    """The model hears one phrase. The owner hears which failure it was."""
    return observation(
        STATUS_UNSUPPORTED,
        FRAMES_UNAVAILABLE,
        owner_note=FRAMES_OWNER.format(detail=detail),
    )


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


def extract_frames(store: Store, path: str, count: int) -> ToolObservation:
    """Save up to `count` frames next to the video and list their virtual paths."""
    virtual, video = store.resolve(path)
    if not video.is_file():
        return observation(STATUS_NOT_FOUND, f"{virtual} is not a file.")
    if video.suffix.lower() not in VIDEO_SUFFIXES:
        return observation(STATUS_INVALID, f"{virtual} is not a video file.")
    try:
        ffmpeg = ffmpeg_exe()
    except FileNotFoundError:
        return _unavailable(FRAMES_DETAIL_MISSING)

    parent, _slash, name = virtual.rpartition("/")
    folder_virtual = f"{parent}/{Path(name).stem}{VIDEO_FRAMES_SUFFIX}"
    try:
        _resolved, folder = store.resolve(folder_virtual)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error))
    folder.mkdir(exist_ok=True)
    for old in folder.glob(_FRAME_GLOB):
        old.unlink()

    rate = DEFAULT_FRAME_RATE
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
        detail = error.strerror or FRAMES_DETAIL_EMPTY
        return _unavailable(detail)
    frames = sorted(folder.glob(_FRAME_GLOB))
    if not frames:
        return _unavailable(FRAMES_DETAIL_EMPTY)
    listed = [f"{folder_virtual}/{frame.name}" for frame in frames[:count]]
    return observation(
        STATUS_OK,
        "Frames saved. Call inspect_image on each one you need.",
        virtual_path=listed[0],
        frames=listed,
    )
