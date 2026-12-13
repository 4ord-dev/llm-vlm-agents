"""The glass menus of the file viewer: file name, trust, and the mode picker."""

from __future__ import annotations

import posixpath
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtWidgets import QWidget

from agent_project.files.viewer import OpenFile
from agent_project.gui.popups import GlassMenu
from agent_project.gui.viewer_consts import (
    ITEM_COPY_REAL,
    ITEM_COPY_VIRTUAL,
    ITEM_REVEAL,
    ITEM_SAVE,
    LABEL_COPY_REAL,
    LABEL_COPY_VIRTUAL,
    LABEL_REVEAL,
    LABEL_SAVE,
    LABEL_TRUST_CANCEL,
    LABEL_TRUST_FILE,
    LABEL_TRUST_PATH,
    TRUST_PATH_GAP,
    VIEWER_MODE_LABELS,
    VIRTUAL_ROOT,
)


@dataclass(frozen=True)
class MenuItem:
    """One entry of the file-name menu. `visible` decides from the file and trust."""

    id: str
    label: str
    visible: Callable[[OpenFile, bool], bool]


FILE_MENU_ITEMS = (
    MenuItem(ITEM_COPY_VIRTUAL, LABEL_COPY_VIRTUAL, lambda _opened, _trusted: True),
    MenuItem(ITEM_COPY_REAL, LABEL_COPY_REAL, lambda _opened, _trusted: True),
    MenuItem(
        ITEM_SAVE,
        LABEL_SAVE,
        lambda opened, trusted: trusted and opened.modified,
    ),
    MenuItem(ITEM_REVEAL, LABEL_REVEAL, lambda _opened, _trusted: True),
)


def build_file_menu(
    parent: QWidget,
    opened: OpenFile,
    trusted: bool,
    handlers: dict[str, Callable[[], None]],
) -> GlassMenu:
    """Visible items only. An item with no handler yet is shown but does nothing."""
    menu = GlassMenu(parent)
    for item in FILE_MENU_ITEMS:
        if not item.visible(opened, trusted):
            continue
        action = menu.addAction(item.label)
        action.setData(item.id)
        handler = handlers.get(item.id)
        if handler is not None:
            action.triggered.connect(lambda _checked=False, run=handler: run())
    return menu


def parent_virtual(virtual: str) -> str:
    """The folder that holds this virtual file."""
    return posixpath.dirname(virtual) or VIRTUAL_ROOT


def build_trust_menu(
    parent: QWidget,
    virtual: str,
    on_file: Callable[[], None],
    on_path: Callable[[str], None],
) -> GlassMenu:
    """Trust this file, trust its folder (shown by virtual path), or cancel."""
    menu = GlassMenu(parent)
    menu.addAction(LABEL_TRUST_FILE, on_file)
    folder = parent_virtual(virtual)
    if folder != VIRTUAL_ROOT:
        menu.addAction(
            f"{LABEL_TRUST_PATH}{TRUST_PATH_GAP}{folder}",
            lambda: on_path(folder),
        )
    menu.addAction(LABEL_TRUST_CANCEL)
    return menu


def build_mode_menu(
    parent: QWidget,
    modes: tuple[str, ...],
    on_pick: Callable[[str], None],
) -> GlassMenu:
    """One item per mode in `modes`. The caller leaves out the current one."""
    menu = GlassMenu(parent)
    for mode in modes:
        action = menu.addAction(VIEWER_MODE_LABELS[mode])
        action.setData(mode)
        action.triggered.connect(lambda _checked=False, picked=mode: on_pick(picked))
    return menu
