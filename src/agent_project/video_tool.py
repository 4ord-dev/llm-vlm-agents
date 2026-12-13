"""extract_frames: sample stills from a video with ffmpeg, then use inspect_image."""

import subprocess
from pathlib import Path

from agent_project.consts import (
    DEFAULT_FRAME_RATE,
    FRAME_EVERY_SECONDS,
    FRAMES_DETAIL_EMPTY,
    FRAMES_DETAIL_MISSING,
    FRAMES_OWNER,
    FRAMES_UNAVAILABLE,
    GRID_FILE_NAME,
    GRID_GAP_PX,
    GRID_MAX_WIDTH_PX,
    LABEL_BAR_PX,
    LABEL_BG,
    LABEL_FONT_PX,
    LABEL_INK,
    LABEL_TEXT_PAD,
    POSTER_FRAMES,
    POSTER_QUALITY,
    POSTER_SEEK,
    POSTER_SUFFIX,
    SECONDS_PER_MINUTE,
    SHEET_BG,
    SHELL_LOCALE,
    SHELL_PATH,
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
    STATUS_TIMEOUT,
    STATUS_UNSUPPORTED,
    TILE_BG,
    TILE_MAX_PX,
    VIDEO_FRAME_NAME,
    VIDEO_FRAMES_SUFFIX,
    VIDEO_RULE,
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


def poster_file(video: Path) -> Path:
    """The cached first-frame still beside the video."""
    return video.with_name(f"{video.stem}{POSTER_SUFFIX}")


def write_poster(video: Path) -> Path | None:
    """Write the first frame next to the video. None when ffmpeg cannot."""
    if not video.is_file():
        return None
    target = poster_file(video)
    if target.is_file() and target.stat().st_mtime >= video.stat().st_mtime:
        return target
    try:
        ffmpeg = ffmpeg_exe()
    except FileNotFoundError:
        return None
    result = _run(
        [
            ffmpeg,
            "-y",
            "-ss",
            POSTER_SEEK,
            "-i",
            str(video),
            "-frames:v",
            POSTER_FRAMES,
            "-q:v",
            POSTER_QUALITY,
            str(target),
        ],
        video.parent,
    )
    if result.returncode != 0 or not target.is_file():
        return None
    return target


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
    stale = folder / GRID_FILE_NAME
    if stale.is_file():
        stale.unlink()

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
    frames = sorted(folder.glob(_FRAME_GLOB))[:count]
    if not frames:
        return _unavailable(FRAMES_DETAIL_EMPTY)
    try:
        write_frame_grid(folder, frames)
    except OSError as error:
        detail = error.strerror or FRAMES_DETAIL_EMPTY
        return _unavailable(detail)
    labels = [frame_label(index) for index in range(1, len(frames) + 1)]
    listed = [f"{folder_virtual}/{frame.name}" for frame in frames]
    grid_virtual = f"{folder_virtual}/{GRID_FILE_NAME}"
    return observation(
        STATUS_OK,
        f"Frame grid saved. {VIDEO_RULE}",
        virtual_path=grid_virtual,
        frames=[grid_virtual, *listed],
        labels=labels,
    )


def is_video_frame_path(virtual: str) -> bool:
    """True for a frame or the grid saved beside a video. Other images are not."""
    path = Path(virtual)
    if not path.parent.name.endswith(VIDEO_FRAMES_SUFFIX):
        return False
    if path.name == GRID_FILE_NAME:
        return True
    return path.name.startswith("frame-") and path.suffix.lower() == ".jpg"


def frame_label(index: int) -> str:
    """Tile caption: `#3 · 00:02` for the third frame at one frame per second."""
    seconds = (index - 1) * FRAME_EVERY_SECONDS
    minutes, sec = divmod(seconds, SECONDS_PER_MINUTE)
    return f"#{index} · {minutes:02d}:{sec:02d}"


def grid_shape(count: int) -> tuple[int, int]:
    """Columns and rows for this many tiles. The last row may be short."""
    if count <= 1:
        return 1, 1
    if count == 2:
        return 2, 1
    if count <= 4:
        return 2, 2
    if count <= 6:
        return 3, 2
    return 3, 3


def tile_side(cols: int) -> int:
    """Tile width that keeps the sheet within the maximum width."""
    gaps = GRID_GAP_PX * (cols + 1)
    room = (GRID_MAX_WIDTH_PX - gaps) // cols
    return min(TILE_MAX_PX, room)


def label_band(index: int, count: int) -> tuple[int, int, int, int]:
    """Pixel box of the caption under tile `index` (1-based)."""
    cols, _rows = grid_shape(count)
    tile = tile_side(cols)
    col = (index - 1) % cols
    row = (index - 1) // cols
    step_x = tile + GRID_GAP_PX
    step_y = tile + LABEL_BAR_PX + GRID_GAP_PX
    x = GRID_GAP_PX + col * step_x
    y = GRID_GAP_PX + row * step_y
    top = y + tile
    return (x, top, x + tile, top + LABEL_BAR_PX)


def write_frame_grid(folder: Path, frames: list[Path]) -> Path:
    """One contact sheet. Each tile is captioned with its number and time."""
    from PIL import Image, ImageDraw, ImageFont

    count = len(frames)
    cols, rows = grid_shape(count)
    tile = tile_side(cols)
    cell_h = tile + LABEL_BAR_PX
    width = cols * tile + GRID_GAP_PX * (cols + 1)
    height = rows * cell_h + GRID_GAP_PX * (rows + 1)
    sheet = Image.new("RGB", (width, height), SHEET_BG)
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(LABEL_FONT_PX)
    for index, frame in enumerate(frames, start=1):
        col = (index - 1) % cols
        row = (index - 1) // cols
        x = GRID_GAP_PX + col * (tile + GRID_GAP_PX)
        y = GRID_GAP_PX + row * (cell_h + GRID_GAP_PX)
        sheet.paste(_tile_image(frame, tile), (x, y))
        band = label_band(index, count)
        draw.rectangle(band, fill=LABEL_BG)
        draw.text(
            (band[0] + LABEL_TEXT_PAD, band[1] + LABEL_TEXT_PAD),
            frame_label(index),
            fill=LABEL_INK,
            font=font,
        )
    target = folder / GRID_FILE_NAME
    sheet.save(target, "PNG")
    return target


def _tile_image(path: Path, tile: int):
    from PIL import Image

    try:
        with Image.open(path) as raw:
            image = raw.convert("RGB")
    except OSError:
        return Image.new("RGB", (tile, tile), TILE_BG)
    image.thumbnail((tile, tile), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (tile, tile), TILE_BG)
    left = (tile - image.width) // 2
    top = (tile - image.height) // 2
    canvas.paste(image, (left, top))
    return canvas
