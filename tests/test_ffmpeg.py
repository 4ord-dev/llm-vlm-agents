"""The shipped ffmpeg binary: imageio-ffmpeg, never PATH."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from agent_project.consts import ENV_FFMPEG, FRAMES_UNAVAILABLE, STATUS_OK
from agent_project.ffmpeg_path import ffmpeg_datas, ffmpeg_exe
from agent_project.tools import execute_tool

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "agentic.spec"
_RAW_EDGE = 16
_RAW_FRAMES = 2


def test_resolver_returns_the_imageio_binary(monkeypatch) -> None:
    monkeypatch.delenv(ENV_FFMPEG, raising=False)
    import imageio_ffmpeg

    path = ffmpeg_exe()
    assert path == imageio_ffmpeg.get_ffmpeg_exe()
    assert Path(path).is_file()


def test_override_env_is_the_binary(monkeypatch, tmp_path: Path) -> None:
    binary = tmp_path / "ffmpeg"
    binary.write_bytes(b"ffmpeg")
    monkeypatch.setenv(ENV_FFMPEG, str(binary))
    assert ffmpeg_exe() == str(binary)


def test_spec_lists_the_bundled_binary() -> None:
    text = SPEC.read_text(encoding="utf-8")
    assert "imageio_ffmpeg" in text
    assert "ffmpeg_datas" in text
    datas = ffmpeg_datas()
    assert len(datas) == 1
    binary, folder = datas[0]
    assert Path(binary).is_file()
    assert folder == "imageio_ffmpeg"
    assert "ffmpeg" in Path(binary).name


def test_a_missing_bundle_is_a_build_error(monkeypatch) -> None:
    def missing() -> str:
        raise FileNotFoundError("gone")

    monkeypatch.setattr("agent_project.ffmpeg_path._bundled_exe", missing)
    with pytest.raises(RuntimeError, match="bundled ffmpeg is missing"):
        ffmpeg_datas()


def test_a_short_clip_yields_frames(store, monkeypatch) -> None:
    monkeypatch.delenv(ENV_FFMPEG, raising=False)
    video = store.resolve("/data")[1] / "tiny.mp4"
    _write_clip(video)
    result = execute_tool(
        store, "extract_frames", {"path": "/data/tiny.mp4", "count": 2}
    )
    assert result.status == STATUS_OK
    assert FRAMES_UNAVAILABLE not in result.text
    assert store.resolve("/data/tiny-frames/frame-01.jpg")[1].is_file()


def _write_clip(video: Path) -> None:
    raw = video.with_suffix(".rgb")
    raw.write_bytes(bytes(_RAW_EDGE * _RAW_EDGE * 3 * _RAW_FRAMES))
    subprocess.run(
        [
            ffmpeg_exe(),
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{_RAW_EDGE}x{_RAW_EDGE}",
            "-r",
            "1",
            "-i",
            str(raw),
            "-frames:v",
            str(_RAW_FRAMES),
            str(video),
        ],
        check=True,
        capture_output=True,
    )
    raw.unlink()
