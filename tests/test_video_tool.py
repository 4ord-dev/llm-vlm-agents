"""extract_frames with fake ffmpeg/ffprobe programs, so no codec is needed."""

import stat
import sys
from pathlib import Path

import pytest

from agent_project import video_tool
from agent_project.consts import (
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
FAKE_FFPROBE = "#!{python}\nprint('12.5')\n"


def _install(tmp_path: Path, monkeypatch, *, ffmpeg=True, ffprobe=True) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    programs = {}
    if ffmpeg:
        programs["ffmpeg"] = FAKE_FFMPEG
    if ffprobe:
        programs["ffprobe"] = FAKE_FFPROBE
    for name, body in programs.items():
        path = bin_dir / name
        path.write_text(body.format(python=sys.executable), encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IEXEC)

    def which(name, path=None):
        found = bin_dir / name
        return str(found) if found.exists() else None

    monkeypatch.setattr(video_tool.shutil, "which", which)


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
    _install(tmp_path, monkeypatch, ffprobe=False)
    result = execute_tool(store, TOOL_EXTRACT_FRAMES, {"path": clip})
    assert result.status == STATUS_OK


def test_missing_ffmpeg_is_a_clear_status(store, clip, tmp_path, monkeypatch) -> None:
    _install(tmp_path, monkeypatch, ffmpeg=False, ffprobe=False)
    result = execute_tool(store, TOOL_EXTRACT_FRAMES, {"path": clip})
    assert result.status == STATUS_UNSUPPORTED
    assert "ffmpeg" in result.text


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
