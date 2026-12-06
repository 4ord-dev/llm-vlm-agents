import pytest

from agent_project.open_targets import (
    OpenTargetError,
    clean_virtual,
    resolve_for_open,
    reveal_command,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("/data/a.txt", "/data/a.txt"),
        ("`/data/a.txt`", "/data/a.txt"),
        ("/data/a.txt.", "/data/a.txt"),
        ("(/data/a.txt),", "/data/a.txt"),
        ("/data/a.txt:12", "/data/a.txt"),
        ("/data/a.txt:12:3", "/data/a.txt"),
        ("/data/a.txt#L9", "/data/a.txt"),
        ('"/data/a.txt":', "/data/a.txt"),
    ],
)
def test_clean_virtual(raw, expected):
    assert clean_virtual(raw) == expected


def test_root_dir_and_file(store, tmp_path):
    root = resolve_for_open(store, "/data")
    assert root.kind == "dir"
    (tmp_path / "data").mkdir(exist_ok=True)
    sub = tmp_path / "data" / "sub"
    sub.mkdir(exist_ok=True)
    (sub / "a.txt").write_text("hi")
    assert resolve_for_open(store, "/data/sub").kind == "dir"
    target = resolve_for_open(store, "`/data/sub/a.txt`:3.")
    assert target.kind == "file" and target.virtual == "/data/sub/a.txt"


def test_notes_root_is_a_folder(store):
    assert resolve_for_open(store, "/notes").kind == "dir"


@pytest.mark.parametrize(
    "bad",
    [
        "/data/missing.txt",
        "/data/../etc/passwd",
        "/etc/passwd",
        "C:/Windows",
        "/Users/x/file",
        "/data/.hidden",
        "relative/path",
        "",
        "/nowhere",
    ],
)
def test_blocked_or_missing(store, bad):
    with pytest.raises(OpenTargetError):
        resolve_for_open(store, bad)


def test_corpus_file_and_root():
    assert resolve_for_open(None, "/corpus").kind == "dir"


def test_reveal_command_per_platform(tmp_path):
    file = tmp_path / "a b.txt"
    assert reveal_command(file, "darwin") == ["open", "-R", str(file)]
    assert reveal_command(file, "win32") == ["explorer", f"/select,{file}"]
    assert reveal_command(file, "linux") is None
