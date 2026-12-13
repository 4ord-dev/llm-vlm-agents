"""extract_frames with a fake ffmpeg program, so no codec is needed."""

import json
import stat
import sys
from pathlib import Path

import pytest
from PIL import Image
from PySide6.QtWidgets import QLabel

from agent_project.agent import system_prompt
from agent_project.consts import (
    ENV_FFMPEG,
    FACTS_SKIP_FRAMES,
    FRAMES_UNAVAILABLE,
    GRID_MAX_WIDTH_PX,
    MAX_VIDEO_FRAMES,
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
    STATUS_UNSUPPORTED,
    TOOL_EXTRACT_FRAMES,
    TOOL_IMAGE_FACTS,
    TOOL_INSPECT_IMAGE,
    VIDEO_RULE,
)
from agent_project.tools import execute_tool
from agent_project.video_tool import frame_label, label_band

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
    payload = json.loads(result.text)
    assert result.virtual_path == "/data/clip-frames/grid.png"
    assert payload["frames"][0] == "/data/clip-frames/grid.png"
    assert payload["frames"][1:] == [
        "/data/clip-frames/frame-01.jpg",
        "/data/clip-frames/frame-02.jpg",
        "/data/clip-frames/frame-03.jpg",
    ]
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


def test_the_grid_has_a_labelled_tile_for_each_frame(
    store, clip, tmp_path, monkeypatch
) -> None:
    _install(tmp_path, monkeypatch)
    count = 4
    result = execute_tool(store, TOOL_EXTRACT_FRAMES, {"path": clip, "count": count})
    payload = json.loads(result.text)
    assert payload["frames"][0].endswith("/grid.png")
    assert VIDEO_RULE in result.text
    labels = [frame_label(index) for index in range(1, count + 1)]
    assert payload["labels"] == labels
    sheet = Image.open(store.resolve(payload["path"])[1])
    assert sheet.width <= GRID_MAX_WIDTH_PX
    for index in range(1, count + 1):
        crop = sheet.crop(label_band(index, count))
        colors = crop.getcolors(maxcolors=crop.width * crop.height)
        assert colors is not None and len(colors) > 1


def test_image_facts_is_skipped_for_the_grid_and_a_frame(
    store, clip, tmp_path, monkeypatch
) -> None:
    _install(tmp_path, monkeypatch)
    result = execute_tool(store, TOOL_EXTRACT_FRAMES, {"path": clip, "count": 2})
    payload = json.loads(result.text)
    grid = payload["frames"][0]
    frame = payload["frames"][1]
    seen = execute_tool(store, TOOL_INSPECT_IMAGE, {"path": grid})
    assert "Record facts with image_facts" not in seen.text
    assert seen.image_host_path is not None
    skipped = execute_tool(
        store,
        TOOL_IMAGE_FACTS,
        {"path": frame, "facts": [{"label": "object", "value": "earth"}]},
    )
    assert FACTS_SKIP_FRAMES in skipped.text
    assert skipped.image_fields == ()
    picture = execute_tool(store, TOOL_INSPECT_IMAGE, {"path": "/data/screen.png"})
    assert "Record facts with image_facts" in picture.text


def test_the_system_prompt_tells_the_model_to_inspect_the_grid_first() -> None:
    assert VIDEO_RULE in system_prompt(False)


def test_the_step_list_shows_the_grid_thumbnail(
    tmp_path, monkeypatch, make_window
) -> None:
    _install(tmp_path, monkeypatch)
    window = make_window()
    host = window._chat.store.resolve("/data")[1]
    (host / "clip.mp4").write_bytes(b"not really a video")
    virtual = "/data/clip.mp4"
    result = execute_tool(
        window._chat.store, TOOL_EXTRACT_FRAMES, {"path": virtual, "count": 2}
    )
    window._activity = window._log.add_activity()
    window._show_tool(TOOL_EXTRACT_FRAMES, {"path": virtual}, result.text)
    thumbs = window._activity.findChildren(QLabel, "activity-thumb")
    assert len(thumbs) == 1
    assert thumbs[0].pixmap() is not None
    assert not thumbs[0].pixmap().isNull()
