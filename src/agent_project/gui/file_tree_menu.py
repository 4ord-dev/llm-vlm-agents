"""What the file tree context menu offers, and why an item is switched off."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QWidget

from agent_project.consts import TRASH_MOUNT_VIRTUAL
from agent_project.devices.backends.base import BackendError
from agent_project.devices.constants import CMD_MKDIR, CMD_MOVE, CMD_WRITE_FILE
from agent_project.devices.hub import DeviceHub
from agent_project.files.ops import (
    OFFLINE_MESSAGE,
    READ_ONLY_MESSAGE,
    UNSUPPORTED_MESSAGE,
)
from agent_project.files.tree import KIND_DEVICE, KIND_LOCAL, FileTree, Root
from agent_project.gui.file_tree_consts import (
    ITEM_COPY_REAL,
    ITEM_COPY_VIRTUAL,
    ITEM_DELETE,
    ITEM_EMPTY_TRASH,
    ITEM_NEW_FILE,
    ITEM_NEW_FOLDER,
    ITEM_OPEN,
    ITEM_RENAME,
    ITEM_REVEAL,
    ITEM_TRASH,
    LABEL_DELETE,
    LABEL_DELETE_PERMANENT,
    LABEL_EMPTY_TRASH,
    LABEL_MOVE_TO_TRASH,
    LABEL_NEW_FILE,
    LABEL_NEW_FOLDER,
    LABEL_OPEN,
    LABEL_RENAME,
    LABEL_REVEAL_FINDER,
    MENU_NAME,
    REASON_NO_REAL_PATH,
    REASON_REMOTE_REVEAL,
    REASON_ROOT_FIXED,
    REASON_TRASH_EMPTY,
    REASON_TRASH_SEALED,
)
from agent_project.gui.popups import GlassMenu
from agent_project.gui.viewer_consts import LABEL_COPY_REAL, LABEL_COPY_VIRTUAL
from agent_project.mounts import StorePathError


@dataclass(frozen=True)
class MenuState:
    """One menu item. `reason` explains a disabled item and is its tooltip."""

    id: str
    label: str
    enabled: bool = True
    reason: str = ""
    default: bool = False


def in_trash(virtual: str) -> bool:
    """True for /trash itself and everything under it."""
    return virtual == TRASH_MOUNT_VIRTUAL or virtual.startswith(
        f"{TRASH_MOUNT_VIRTUAL}/"
    )


def root_of(roots: list[Root], virtual: str) -> Root | None:
    """The deepest root that holds this virtual path."""
    best: Root | None = None
    for root in roots:
        inside = virtual == root.virtual or virtual.startswith(f"{root.virtual}/")
        if inside and (best is None or len(root.virtual) > len(best.virtual)):
            best = root
    return best


def write_block(
    tree: FileTree, hub: DeviceHub | None, virtual: str, commands: tuple[str, ...]
) -> str:
    """Why this path cannot be written to, or an empty string when it can."""
    root = root_of(tree.list_roots(), virtual)
    if root is None:
        return ""
    if not root.online:
        return OFFLINE_MESSAGE
    if root.read_only:
        return READ_ONLY_MESSAGE
    if root.kind != KIND_DEVICE:
        return ""
    return _missing_tool(tree, hub, virtual, commands)


def _missing_tool(
    tree: FileTree, hub: DeviceHub | None, virtual: str, commands: tuple[str, ...]
) -> str:
    if hub is None:
        return OFFLINE_MESSAGE
    try:
        device = hub.device(tree.locate(virtual).device_id)
    except (BackendError, StorePathError):
        return UNSUPPORTED_MESSAGE
    if all(command in device.capabilities for command in commands):
        return ""
    return UNSUPPORTED_MESSAGE


def menu_states(
    tree: FileTree,
    hub: DeviceHub | None,
    virtual: str,
    folder: str,
    *,
    is_dir: bool,
    is_root: bool,
) -> list[MenuState | None]:
    """The items for one row, with None where a separator goes."""
    paths = [
        MenuState(ITEM_COPY_VIRTUAL, LABEL_COPY_VIRTUAL),
        _real_path_state(tree, virtual),
    ]
    if virtual == TRASH_MOUNT_VIRTUAL:
        return _trash_root_states(tree, paths)
    if in_trash(virtual):
        delete = write_block(tree, hub, virtual, (CMD_MOVE, CMD_MKDIR))
        forget = MenuState(ITEM_DELETE, LABEL_DELETE_PERMANENT, not delete, delete)
        return [forget, None, *paths]
    new_file = write_block(tree, hub, folder, (CMD_WRITE_FILE,))
    new_folder = write_block(tree, hub, folder, (CMD_MKDIR,))
    delete = (
        REASON_ROOT_FIXED
        if is_root
        else write_block(tree, hub, virtual, (CMD_MOVE, CMD_MKDIR))
    )
    rename = (
        REASON_ROOT_FIXED if is_root else write_block(tree, hub, virtual, (CMD_MOVE,))
    )
    states: list[MenuState | None] = [
        MenuState(ITEM_NEW_FILE, LABEL_NEW_FILE, not new_file, new_file),
        MenuState(ITEM_NEW_FOLDER, LABEL_NEW_FOLDER, not new_folder, new_folder),
        None,
        MenuState(ITEM_RENAME, LABEL_RENAME, not rename, rename),
        None,
        MenuState(ITEM_TRASH, LABEL_MOVE_TO_TRASH, not delete, delete, True),
        MenuState(ITEM_DELETE, LABEL_DELETE, not delete, delete),
        None,
        *paths,
        _reveal_state(tree, virtual),
    ]
    if not is_dir:
        states.extend([None, MenuState(ITEM_OPEN, LABEL_OPEN)])
    return states


def _trash_root_states(
    tree: FileTree, paths: list[MenuState]
) -> list[MenuState | None]:
    try:
        empty = not tree.list_children(TRASH_MOUNT_VIRTUAL)
    except StorePathError:
        empty = True
    reason = REASON_TRASH_EMPTY if empty else ""
    return [
        MenuState(ITEM_NEW_FILE, LABEL_NEW_FILE, False, REASON_TRASH_SEALED),
        MenuState(ITEM_NEW_FOLDER, LABEL_NEW_FOLDER, False, REASON_TRASH_SEALED),
        None,
        MenuState(ITEM_EMPTY_TRASH, LABEL_EMPTY_TRASH, not empty, reason),
        None,
        *paths,
        _reveal_state(tree, TRASH_MOUNT_VIRTUAL),
    ]


def _real_path_state(tree: FileTree, virtual: str) -> MenuState:
    try:
        tree.locate(virtual)
    except StorePathError:
        return MenuState(ITEM_COPY_REAL, LABEL_COPY_REAL, False, REASON_NO_REAL_PATH)
    return MenuState(ITEM_COPY_REAL, LABEL_COPY_REAL)


def _reveal_state(tree: FileTree, virtual: str) -> MenuState:
    try:
        local = tree.locate(virtual).kind == KIND_LOCAL
    except StorePathError:
        local = False
    if local:
        return MenuState(ITEM_REVEAL, LABEL_REVEAL_FINDER)
    return MenuState(ITEM_REVEAL, LABEL_REVEAL_FINDER, False, REASON_REMOTE_REVEAL)


def build_menu(
    parent: QWidget,
    states: list[MenuState | None],
    handlers: dict[str, Callable[[], None]],
) -> GlassMenu:
    """A glass menu. A disabled item keeps its reason as the tooltip."""
    menu = GlassMenu(parent)
    menu.setObjectName(MENU_NAME)
    menu.setToolTipsVisible(True)
    for state in states:
        if state is None:
            menu.addSeparator()
            continue
        action = menu.addAction(state.label)
        action.setData(state.id)
        action.setEnabled(state.enabled)
        action.setToolTip(state.reason)
        if state.default:
            _make_default(menu, action)
        handler = handlers.get(state.id)
        if handler is not None:
            action.triggered.connect(lambda _checked=False, run=handler: run())
    return menu


def _make_default(menu: GlassMenu, action: QAction) -> None:
    font = action.font()
    font.setBold(True)
    action.setFont(font)
    menu.setDefaultAction(action)
