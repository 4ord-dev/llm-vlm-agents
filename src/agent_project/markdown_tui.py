"""Small Markdown-to-Rich markup renderer for TUI replies."""

import re

from agent_project.consts import TUI_TABLE_MAX_CELL_CHARS

_BOLD = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_CODE = re.compile(r"`([^`]+)`")
_ITALIC = re.compile(r"(?<!\*)\*(?!\*)([^*]+?)(?<!\*)\*(?!\*)")
_STRIKE = re.compile(r"~~(.+?)~~")
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_ULIST = re.compile(r"^(\s*)([-*•])\s+(.*)$")
_OLIST = re.compile(r"^(\s*)(\d+)\.\s+(.*)$")
_TASK = re.compile(r"^(\s*)[-*]\s+\[([ xX])\]\s+(.*)$")
_BLOCKQUOTE = re.compile(r"^(>+)\s?(.*)$")
_FENCE = re.compile(r"^```(\w*)\s*$")
_IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
_TABLE_ROW = re.compile(r"^\|.+\|\s*$")
_TABLE_SEP_CELL = re.compile(r"^:?-{3,}:?$")
_RULE = frozenset({"---", "***", "___", "- - -"})

_H1 = "bold #ffffff"
_H2 = "bold #e8e8e8"
_H3 = "bold #cfcfcf"
_H4 = "bold #b8b8b8"
_H5 = "#b0b0b0"
_H6 = "#a0a0a0"
_HEADING_STYLES = (_H1, _H2, _H3, _H4, _H5, _H6)
_BODY = "#7ee787"
_BULLET = "#9c9c9c"
_RULE_STYLE = "#3a3a3a"
_LINK_STYLE = "underline #9cdcfe"
_URL_STYLE = "#8a8a8a"
_IMAGE_STYLE = "#c8c8c8"
_QUOTE_BAR = "#6a6a6a"
_QUOTE_BODY = "#b8b8b8"
_CODE_LANG = "#9c9c9c"
_CODE_LINE = "#d6d6d6"
_TABLE_BORDER = "#5a5a5a"
_DONE = "#7ee787"
_OPEN = "#8a8a8a"


def render_reply(text: str) -> str:
    """Turn a subset of Markdown into Rich markup for the answer pane."""
    lines = text.splitlines()
    out: list[str] = []
    index = 0
    while index < len(lines):
        raw = lines[index]
        fence = _FENCE.match(raw.strip())
        if fence:
            chunk, index = _take_fence(lines, index, fence.group(1) or "")
            out.extend(chunk)
            continue
        if _is_table_header(lines, index):
            chunk, index = _take_table(lines, index)
            out.extend(chunk)
            continue
        out.append(_render_line(raw))
        index += 1
    return "\n".join(out)


def _take_fence(
    lines: list[str], start: int, language: str
) -> tuple[list[str], int]:
    block: list[str] = []
    index = start + 1
    while index < len(lines) and not _FENCE.match(lines[index].strip()):
        block.append(lines[index])
        index += 1
    if index < len(lines):
        index += 1
    label = language or "code"
    rendered = [f"[{_CODE_LANG}]{label}[/]"]
    if not block:
        rendered.append(f"[{_CODE_LINE}] [/]")
        return rendered, index
    for line in block:
        rendered.append(f"[{_CODE_LINE}]{_escape(line) or ' '}[/]")
    return rendered, index


def _is_table_header(lines: list[str], index: int) -> bool:
    if index + 1 >= len(lines):
        return False
    if not _TABLE_ROW.match(lines[index].strip()):
        return False
    return _is_separator_row(lines[index + 1].strip())


def _is_separator_row(raw: str) -> bool:
    cells = _split_row(raw)
    if len(cells) < 1:
        return False
    return all(_TABLE_SEP_CELL.match(cell.replace(" ", "")) for cell in cells)


def _take_table(lines: list[str], start: int) -> tuple[list[str], int]:
    header = _split_row(lines[start].strip())
    aligns = _alignments(_split_row(lines[start + 1].strip()))
    rows: list[list[str]] = []
    index = start + 2
    while index < len(lines) and _TABLE_ROW.match(lines[index].strip()):
        rows.append(_split_row(lines[index].strip()))
        index += 1
    column_count = max(
        [len(header), len(aligns), *(len(row) for row in rows)],
        default=len(header),
    )
    header = _pad_row(header, column_count)
    aligns = (aligns + ("left",) * column_count)[:column_count]
    body = [_pad_row(row, column_count) for row in rows]
    widths = [
        min(
            TUI_TABLE_MAX_CELL_CHARS,
            max(
                _visible_len(header[col]),
                *( _visible_len(row[col]) for row in body ),
            ),
        )
        for col in range(column_count)
    ]
    rendered = [
        _format_table_row(header, widths, aligns, header_row=True),
        _format_table_rule(widths),
    ]
    rendered.extend(
        _format_table_row(row, widths, aligns, header_row=False) for row in body
    )
    return rendered, index


def _split_row(raw: str) -> list[str]:
    stripped = raw.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _alignments(cells: list[str]) -> tuple[str, ...]:
    aligns: list[str] = []
    for cell in cells:
        token = cell.replace(" ", "")
        if token.startswith(":") and token.endswith(":"):
            aligns.append("center")
            continue
        if token.endswith(":"):
            aligns.append("right")
            continue
        aligns.append("left")
    return tuple(aligns)


def _pad_row(row: list[str], count: int) -> list[str]:
    extra = count - len(row)
    if extra <= 0:
        return row[:count]
    return row + [""] * extra


def _clip(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    if width <= 1:
        return text[:width]
    return text[: width - 1] + "…"


def _visible_len(text: str) -> int:
    return len(_clip(text, TUI_TABLE_MAX_CELL_CHARS))


def _format_cell(text: str, width: int, align: str) -> str:
    clipped = _clip(text, width)
    if align == "right":
        return clipped.rjust(width)
    if align == "center":
        return clipped.center(width)
    return clipped.ljust(width)


def _format_table_row(
    cells: list[str],
    widths: list[int],
    aligns: tuple[str, ...],
    *,
    header_row: bool,
) -> str:
    style = "#ffffff" if header_row else _BODY
    parts = [
        _escape(_format_cell(cell, widths[index], aligns[index]))
        for index, cell in enumerate(cells)
    ]
    bar = f"[{_TABLE_BORDER}]│[/]"
    inner = f" {bar} ".join(f"[{style}]{part}[/]" for part in parts)
    return f"{bar} {inner} {bar}"


def _format_table_rule(widths: list[int]) -> str:
    bar = f"[{_TABLE_BORDER}]┼[/]"
    chunks = [f"[{_TABLE_BORDER}]{'─' * width}[/]" for width in widths]
    left = f"[{_TABLE_BORDER}]├[/]"
    right = f"[{_TABLE_BORDER}]┤[/]"
    return left + bar.join(chunks) + right


def _render_line(raw: str) -> str:
    stripped = raw.strip()
    if not stripped:
        return ""
    if stripped in _RULE:
        return f"[{_RULE_STYLE}]────────[/]"
    heading = _HEADING.match(raw)
    if heading:
        level = min(len(heading.group(1)), len(_HEADING_STYLES))
        style = _HEADING_STYLES[level - 1]
        return f"[{style}]{_inline(heading.group(2))}[/]"
    quote = _BLOCKQUOTE.match(raw)
    if quote:
        depth = len(quote.group(1))
        bar = f"[{_QUOTE_BAR}]│[/] " * depth
        return f"{bar}[{_QUOTE_BODY}]{_inline(quote.group(2))}[/]"
    task = _TASK.match(raw)
    if task:
        done = task.group(2).lower() == "x"
        mark = f"[{_DONE}]x[/]" if done else f"[{_OPEN}] [/]"
        return (
            f"{task.group(1)}[{_BULLET}]{mark}[/] "
            f"[{_BODY}]{_inline(task.group(3))}[/]"
        )
    unordered = _ULIST.match(raw)
    if unordered:
        body = _inline(unordered.group(3))
        return f"{unordered.group(1)}[{_BULLET}]•[/] [{_BODY}]{body}[/]"
    ordered = _OLIST.match(raw)
    if ordered:
        body = _inline(ordered.group(3))
        return (
            f"{ordered.group(1)}[{_BULLET}]{ordered.group(2)}.[/] "
            f"[{_BODY}]{body}[/]"
        )
    return f"[{_BODY}]{_inline(raw)}[/]"


def _inline(text: str) -> str:
    chunks: list[str] = []

    def keep_image(match: re.Match[str]) -> str:
        alt = match.group(1).strip() or "image"
        url = match.group(2).strip()
        token = f"\0I{len(chunks)}\0"
        chunks.append(
            f"[{_IMAGE_STYLE}]image[/] {_escape(alt)} "
            f"[{_URL_STYLE}]{_escape(url)}[/]"
        )
        return token

    def keep_link(match: re.Match[str]) -> str:
        label = match.group(1).strip()
        url = match.group(2).strip()
        token = f"\0L{len(chunks)}\0"
        chunks.append(
            f"[{_LINK_STYLE}]{_escape(label)}[/] "
            f"[{_URL_STYLE}]{_escape(url)}[/]"
        )
        return token

    text = _IMAGE.sub(keep_image, text)
    text = _LINK.sub(keep_link, text)
    text = _escape(text)
    text = _CODE.sub(lambda match: f"[reverse]{match.group(1)}[/]", text)
    text = _BOLD.sub(
        lambda match: f"[bold]{match.group(1) or match.group(2)}[/]",
        text,
    )
    text = _STRIKE.sub(lambda match: f"[strike]{match.group(1)}[/]", text)
    text = _ITALIC.sub(lambda match: f"[italic]{match.group(1)}[/]", text)
    for index, chunk in enumerate(chunks):
        text = text.replace(f"\\0I{index}\\0", chunk).replace(
            f"\\0L{index}\\0", chunk
        )
        text = text.replace(f"\0I{index}\0", chunk).replace(f"\0L{index}\0", chunk)
    return text


def _escape(text: str) -> str:
    return text.replace("[", "\\[")
