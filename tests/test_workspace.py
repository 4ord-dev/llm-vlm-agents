from pathlib import Path

import pytest

from agent_project.agent import _user_goal_message
from agent_project.attachments import import_host_file, import_host_image
from agent_project.board_image import write_desk_images
from agent_project.consts import (
    APP_DIR_NAME,
    DEFAULT_MOUNT_VIRTUAL,
    NOTES_MOUNT_VIRTUAL,
)
from agent_project.mounts import Mount, Store, StorePathError
from agent_project.workspace import (
    WorkspaceSpec,
    create_workspace,
    load_workspace,
    slug_virtual,
    validate_workspace_dir,
)


def test_slug_avoids_reserved_roots() -> None:
    assert slug_virtual("data") != DEFAULT_MOUNT_VIRTUAL
    assert slug_virtual("notes") != NOTES_MOUNT_VIRTUAL
    assert slug_virtual("trash") != "/trash"
    assert slug_virtual("Shop App") == "/shop-app"


def test_workspace_hides_agentic_from_project_mount(tmp_path: Path) -> None:
    folder = tmp_path / "proj"
    folder.mkdir()
    secret = folder / APP_DIR_NAME / "mcp-servers.json"
    spec = WorkspaceSpec(
        name="Demo",
        workspace_dir=folder,
        use_global_management=False,
        use_mounting_points=False,
    )
    path = create_workspace(spec)
    scope = load_workspace(path)
    store = scope.store()
    listing = store.resolve("/demo")
    assert listing[1] == folder.resolve()
    with pytest.raises(StorePathError):
        store.resolve("/demo/.agentic")
    with pytest.raises(StorePathError):
        store.resolve("/demo/.agentic/mcp-servers.json")
    virtual, host = store.resolve("/data")
    assert virtual == "/data"
    assert APP_DIR_NAME in host.parts
    assert secret.is_file()


def test_import_image_stays_under_data(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AGENTIC_HOME", str(tmp_path / "home"))
    from agent_project.paths import global_home
    from agent_project.scope import global_scope

    global_home()
    pics = tmp_path / "pics"
    pics.mkdir()
    write_desk_images(pics)
    scope = global_scope()
    virtual = import_host_image(scope, pics / "screen.png")
    note = tmp_path / "note.pdf"
    note.write_bytes(b"%PDF-1.4")
    pdf_virtual = import_host_file(scope, note)
    assert pdf_virtual.endswith(".pdf")
    assert virtual.startswith("/data/attachments/")
    host = scope.store().resolve(virtual)[1]
    assert host.is_file()
    message = _user_goal_message("analyze the image", scope.store(), [virtual])
    text = message["content"][0]["text"]
    assert virtual in text
    assert any(part.get("type") == "image_url" for part in message["content"])
    outside = tmp_path / "escape.png"
    with pytest.raises(StorePathError):
        Store([Mount("/data", tmp_path / "home" / "data")]).resolve(str(outside))


def test_path_status_rejects_missing(tmp_path: Path) -> None:
    assert validate_workspace_dir(str(tmp_path / "nope"))
    assert validate_workspace_dir(str(tmp_path)) is None
