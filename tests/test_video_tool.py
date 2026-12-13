"""extract_frames with a fake ffmpeg program, so no codec is needed."""

import stat
import sys
from pathlib import Path

import pytest

from agent_project.consts import (
    ENV_FFMPEG,
    FRAMES_UNAVAILABLE,
    MAX_VIDEO_FRAMES,
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
    STATUS_UNSUPPORTED,
    TOOL_EXTRACT_FRAMES,
)
from agent_project.tools import execute_tool

FAKE_FFMPEG = """#!{python}
import sys
args = sys.argv[1:]
pattern = args[-1]
count = int(args[args.index("-frames:v") + 1])
for number in range(1, count + 1):
    open(pattern % number, "wb").write(b"\\xff\\xd8\\xff\\xd9")
"""
def _install(tmp_path: Path, monkeypatch, *, ffmpeg=True) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    path = bin_dir / "ffmpeg"
    if ffmpeg:
        path.write_text(FAKE_FFMPEG.format(python=sys.executable), encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
        monkeypatch.setenv(ENV_FFMPEG, str(path))
        return
    monkeypatch.setenv(ENV_FFMPEG, str(bin_dir / "missing-ffmpeg"))


@pytest.fixture
def clip(store) -> str:
    host = store.resolve("/data")[1] / "clip.mp4"
    host.write_bytes(b"not really a video")
    return "/data/clip.mp4"


def test_frames_are_saved_next_to_the_video(store, clip, tmp_path, monkeypatch) -> None:
    _install(tmp_path, monkeypatch)
    result = execute_tool(store, TOOL_EXTRACT_FRAMES, {"path": clip, "count": 3})
    assert result.status == STATUS_OK
    assert result.virtual_path == "/data/clip-frames/frame-01.jpg"
    assert str(tmp_path) not in result.text
    assert store.resolve("/data/clip-frames/frame-03.jpg")[1].is_file()


def test_works_without_ffprobe(store, clip, tmp_path, monkeypatch) -> None:
    _install(tmp_path, monkeypatch)
    result = execute_tool(store, TOOL_EXTRACT_FRAMES, {"path": clip})
    assert result.status == STATUS_OK


def test_missing_ffmpeg_is_a_clear_status(store, clip, tmp_path, monkeypatch) -> None:
    _install(tmp_path, monkeypatch, ffmpeg=False)
    result = execute_tool(store, TOOL_EXTRACT_FRAMES, {"path": clip})
    assert result.status == STATUS_UNSUPPORTED
    assert FRAMES_UNAVAILABLE in result.text
    assert "install" not in result.text
    assert "was not found" in result.owner_note


def test_frame_count_is_capped(store, clip, tmp_path, monkeypatch) -> None:
    _install(tmp_path, monkeypatch)
    result = execute_tool(
        store, TOOL_EXTRACT_FRAMES, {"path": clip, "count": MAX_VIDEO_FRAMES + 1}
    )
    assert "Tool error" in result.text


def test_non_video_and_missing_and_escape(store, tmp_path, monkeypatch) -> None:
    _install(tmp_path, monkeypatch)
    inbox = execute_tool(store, TOOL_EXTRACT_FRAMES, {"path": "/data/inbox.md"})
    assert inbox.status == STATUS_INVALID
    gone = execute_tool(store, TOOL_EXTRACT_FRAMES, {"path": "/data/none.mp4"})
    assert gone.status == STATUS_NOT_FOUND
    out = execute_tool(store, TOOL_EXTRACT_FRAMES, {"path": "/data/../x.mp4"})
    assert "Tool error" in out.text
