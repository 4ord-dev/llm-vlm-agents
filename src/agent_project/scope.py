"""Global vs workspace runtime: mounts, sessions, and hidden Agentic dirs."""

from dataclasses import dataclass, field
from pathlib import Path

from agent_project.consts import (
    APP_NAME,
    DEFAULT_MOUNT_VIRTUAL,
    NOTES_MOUNT_VIRTUAL,
    TRASH_MOUNT_VIRTUAL,
)
from agent_project.files.trash import migrate_legacy_trash
from agent_project.mounts import Mount, Store
from agent_project.paths import (
    catalog_file,
    data_host,
    ensure_agentic_tree,
    global_home,
    notes_host,
    sessions_root,
    trash_host,
)


@dataclass
class RuntimeScope:
    """Where chats, MCP, /data, and /notes live for this window."""

    title: str
    is_workspace: bool
    workspace_name: str
    workspace_dir: Path | None
    config_root: Path
    management_root: Path
    extra_mounts: list[Mount] = field(default_factory=list)
    hidden_roots: tuple[Path, ...] = ()

    def chats_root(self) -> Path:
        return sessions_root(self.config_root)

    def mcp_catalog(self) -> Path:
        return catalog_file(self.config_root)

    def store(self) -> Store:
        ensure_agentic_tree(self.management_root)
        mounts = [
            Mount(DEFAULT_MOUNT_VIRTUAL, data_host(self.management_root)),
            Mount(NOTES_MOUNT_VIRTUAL, notes_host(self.management_root)),
            Mount(TRASH_MOUNT_VIRTUAL, trash_host(self.management_root)),
            *self.extra_mounts,
        ]
        hidden = [item.resolve() for item in self.hidden_roots]
        if self.workspace_dir is not None:
            hidden.append((self.workspace_dir / ".agentic").resolve())
        store = Store(mounts, hidden_roots=hidden)
        migrate_legacy_trash(store)
        return store


def global_scope() -> RuntimeScope:
    home = global_home()
    return RuntimeScope(
        title=APP_NAME,
        is_workspace=False,
        workspace_name="",
        workspace_dir=None,
        config_root=home,
        management_root=home,
        hidden_roots=(home,),
    )
