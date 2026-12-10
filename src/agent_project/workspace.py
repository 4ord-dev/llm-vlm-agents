"""Workspace files and the folders an agent must never rewrite."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from agent_project.consts import (
    APP_DIR_NAME,
    APP_NAME,
    DEVICE_NAMESPACE_ROOTS,
    RESERVED_VIRTUAL_ROOTS,
    WORKSPACE_FILE_SUFFIX,
    WORKSPACE_NAME_MAX_CHARS,
    WORKSPACE_VIRTUAL_POSTFIX,
)
from agent_project.mounts import (
    Mount,
    StorePathError,
    is_reserved_mount,
    normalize_virtual_path,
    reserved_mount_message,
)
from agent_project.paths import ensure_agentic_tree, global_home
from agent_project.scope import RuntimeScope

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]*$")
_SLUG = re.compile(r"[^a-z0-9]+")
_WORKSPACE_VERSION = 1


@dataclass
class WorkspaceSpec:
    """Owner choices from the new-workspace wizard."""

    name: str
    workspace_dir: Path
    use_global_management: bool = False
    use_mounting_points: bool = False
    mounts: list[tuple[str, str]] = field(default_factory=list)


def workspace_file_path(workspace_dir: Path, name: str) -> Path:
    return workspace_dir / f"{_file_stem(name)}{WORKSPACE_FILE_SUFFIX}"


def slug_virtual(name: str, taken: set[str] | None = None) -> str:
    """/{name} with a postfix when /data or /notes is taken."""
    used = set(RESERVED_VIRTUAL_ROOTS) | set(DEVICE_NAMESPACE_ROOTS)
    if taken:
        used.update(taken)
    slug = _SLUG.sub("-", name.strip().casefold()).strip("-") or "workspace"
    candidate = f"/{slug}"
    if candidate not in used:
        return candidate
    index = 2
    while True:
        tagged = f"/{slug}{WORKSPACE_VIRTUAL_POSTFIX}"
        if index > 2:
            tagged = f"/{slug}{WORKSPACE_VIRTUAL_POSTFIX}{index}"
        if tagged not in used:
            return tagged
        index += 1


def validate_name(name: str) -> str | None:
    cleaned = name.strip()
    if not cleaned:
        return "Name a workspace."
    if len(cleaned) > WORKSPACE_NAME_MAX_CHARS:
        return f"Use at most {WORKSPACE_NAME_MAX_CHARS} characters."
    if _NAME.fullmatch(cleaned) is None:
        return "Use letters, digits, spaces, dot, underscore, or hyphen."
    return None


def validate_workspace_dir(raw: str) -> str | None:
    text = raw.strip()
    if not text:
        return "Choose a folder."
    folder = Path(text).expanduser()
    if not folder.exists():
        return "That folder does not exist."
    if not folder.is_dir():
        return "That path is not a folder."
    return None


def validate_spec(spec: WorkspaceSpec) -> str | None:
    error = validate_name(spec.name)
    if error:
        return error
    error = validate_workspace_dir(str(spec.workspace_dir))
    if error:
        return error
    if not spec.use_mounting_points:
        return None
    if not spec.mounts:
        return "Add at least one mount."
    seen: set[str] = set()
    for host, virtual in spec.mounts:
        folder = Path(host).expanduser()
        if not folder.is_dir():
            return f"{host} is not a folder."
        try:
            cleaned = normalize_virtual_path(virtual)
        except StorePathError as exc:
            return str(exc)
        if cleaned in RESERVED_VIRTUAL_ROOTS:
            return f"{cleaned} is reserved for Agentic storage."
        if is_reserved_mount(cleaned):
            return reserved_mount_message(cleaned)
        if cleaned in seen:
            return f"{cleaned} is already used."
        seen.add(cleaned)
    return None


def create_workspace(spec: WorkspaceSpec) -> Path:
    """Write the workspace file and .agentic tree. Returns the workspace file."""
    error = validate_spec(spec)
    if error:
        raise ValueError(error)
    workspace_dir = spec.workspace_dir.expanduser().resolve()
    config = ensure_agentic_tree(workspace_dir / APP_DIR_NAME)
    extra = _extra_mounts(spec, workspace_dir)
    payload = {
        "version": _WORKSPACE_VERSION,
        "name": spec.name.strip(),
        "workspace_dir": str(workspace_dir),
        "use_global_management": spec.use_global_management,
        "use_mounting_points": spec.use_mounting_points,
        "mounts": [{"host": host, "virtual": virtual} for host, virtual in extra],
    }
    path = workspace_file_path(workspace_dir, spec.name)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    del config
    return path


def load_workspace(path: Path) -> RuntimeScope:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("That workspace file is not valid.")
    name = str(payload.get("name") or "").strip()
    error = validate_name(name)
    if error:
        raise ValueError(error)
    workspace_dir = Path(str(payload.get("workspace_dir") or path.parent)).resolve()
    if not workspace_dir.is_dir():
        raise ValueError("The workspace folder is missing.")
    config = ensure_agentic_tree(workspace_dir / APP_DIR_NAME)
    use_global = bool(payload.get("use_global_management"))
    management = global_home() if use_global else config
    mounts: list[Mount] = []
    for item in payload.get("mounts") or []:
        if not isinstance(item, dict):
            continue
        host = Path(str(item.get("host") or "")).expanduser()
        virtual = str(item.get("virtual") or "")
        if not host.is_dir() or not virtual:
            continue
        cleaned = normalize_virtual_path(virtual)
        if is_reserved_mount(cleaned):
            continue
        mounts.append(Mount(cleaned, host))
    return RuntimeScope(
        title=f"(Workspace) {name}",
        is_workspace=True,
        workspace_name=name,
        workspace_dir=workspace_dir,
        config_root=config,
        management_root=management,
        extra_mounts=mounts,
        hidden_roots=(config.resolve(),),
    )


def window_title(scope: RuntimeScope) -> str:
    if scope.is_workspace:
        return f"(Workspace) {scope.workspace_name}"
    return APP_NAME


def _file_stem(name: str) -> str:
    slug = _SLUG.sub("-", name.strip().casefold()).strip("-") or "workspace"
    return slug


def _extra_mounts(spec: WorkspaceSpec, workspace_dir: Path) -> list[tuple[str, str]]:
    if spec.use_mounting_points:
        cleaned: list[tuple[str, str]] = []
        for host, virtual in spec.mounts:
            folder = Path(host).expanduser().resolve()
            cleaned_virtual = normalize_virtual_path(virtual)
            if is_reserved_mount(cleaned_virtual):
                raise ValueError(reserved_mount_message(cleaned_virtual))
            cleaned.append((str(folder), cleaned_virtual))
        return cleaned
    virtual = slug_virtual(spec.name)
    return [(str(workspace_dir), virtual)]
