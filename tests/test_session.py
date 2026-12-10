import asyncio
import json
from pathlib import Path

from textual.containers import VerticalScroll
from textual.widgets import Button, Input, OptionList, Select, Static

from agent_project.consts import (
    CHAT_TITLE_CHARS,
    PROVIDER_CUSTOM,
    TUI_FOLD_RESULT_LINES,
)
from agent_project.mcp_service import desk_endpoint
from agent_project.session import (
    delete_chat,
    empty_session,
    list_chats,
    load_chat,
    load_session,
    migrate_legacy_session,
    note_prompt,
    rename_chat,
    save_chat,
    save_session,
    strip_message,
    title_from_turns,
)
from agent_project.tui import (
    DeskApp,
    GoalInput,
    RunTurn,
    chat_list_prompt,
    cost_detail_line,
    should_fold_result,
)


def test_strip_message_drops_image_payload() -> None:
    cleaned = strip_message(
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "look"},
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/png;base64,AAAA"},
                },
            ],
        }
    )
    assert cleaned["content"][1] == {"type": "text", "text": "[image]"}


def test_save_and_load_session(tmp_path: Path) -> None:
    path = tmp_path / "session.json"
    save_session(
        [
            {"role": "system", "content": "sys"},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "see"},
                    {
                        "type": "image_url",
                        "image_url": {"url": "data:image/png;base64,x"},
                    },
                ],
            },
        ],
        [{"goal": "Hello", "answer": "Hi", "steps": 1}],
        path,
    )
    loaded = load_session(path)
    assert loaded["messages"][0]["content"] == "sys"
    assert loaded["messages"][1]["content"][1]["text"] == "[image]"
    assert loaded["turns"][0]["goal"] == "Hello"


def test_load_session_missing_or_corrupt(tmp_path: Path) -> None:
    missing = tmp_path / "none.json"
    assert load_session(missing) == {"messages": [], "turns": []}
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert load_session(bad) == {"messages": [], "turns": []}


def test_run_turn_snapshot_roundtrip() -> None:
    snapshot = {
        "goal": "Hello",
        "events": [("step", "step 1"), ("action", "list_store")],
        "tools": ["list_store"],
        "steps": 1,
        "cost_usd": 0.0002,
        "elapsed_s": 3,
        "answer": "You have files.",
        "cited": ["/data/inbox.md"],
    }
    turn = RunTurn("Hello", snapshot=snapshot)
    restored = turn.snapshot()
    assert restored["goal"] == "Hello"
    assert restored["tools"] == ["list_store"]
    assert restored["answer"] == "You have files."
    assert restored["events"][1][1] == "list_store"


def test_title_from_turns_uses_first_goal() -> None:
    assert title_from_turns([]) == "New chat"
    assert title_from_turns([{"goal": "Hello there"}]) == "Hello there"
    assert title_from_turns([{"goal": "", "attachments": ["/data/a.mp4"]}]) == (
        "Attachments"
    )


def test_save_list_and_load_chats(tmp_path: Path) -> None:
    first = empty_session()
    first["turns"] = [{"goal": "Hello", "answer": "Hi"}]
    first["messages"] = [{"role": "user", "content": "Hello"}]
    save_chat(first, tmp_path)
    second = empty_session()
    second["turns"] = [{"goal": "Notes", "answer": "Listed"}]
    save_chat(second, tmp_path)
    chats = list_chats(tmp_path)
    titles = {item["title"] for item in chats}
    assert titles == {"Notes", "Hello"}
    assert chats[0]["title"] == "Notes"
    loaded = load_chat(first["id"], tmp_path)
    assert loaded is not None
    assert loaded["turns"][0]["goal"] == "Hello"


def test_migrate_legacy_session(tmp_path: Path) -> None:
    traces = tmp_path / "traces"
    traces.mkdir()
    save_session(
        [{"role": "user", "content": "Hi"}],
        [{"goal": "Hi", "answer": "Hello"}],
        traces / "session.json",
    )
    session_id = migrate_legacy_session(tmp_path)
    assert session_id
    assert not (traces / "session.json").exists()
    loaded = load_chat(session_id, tmp_path)
    assert loaded is not None
    assert loaded["title"] == "Hi"


def test_tui_starts_as_new_chat(tmp_path: Path) -> None:
    chat = empty_session()
    chat["messages"] = [{"role": "user", "content": "Hello"}]
    chat["turns"] = [
        {
            "goal": "Hello",
            "events": [["step", "step 1"]],
            "tools": [],
            "steps": 1,
            "cost_usd": 0.0001,
            "elapsed_s": 2,
            "answer": "Hi there",
            "cited": [],
        }
    ]
    save_chat(chat, tmp_path)
    app = DeskApp(chats_root=tmp_path)

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            assert list(app.query(RunTurn)) == []
            assert app.query("#empty")
            listing = app.query_one("#chat-list", OptionList)
            assert listing.option_count == 1
            assert app.query_one("#new-chat")

    asyncio.run(scenario())


def test_new_chat_while_already_new_chat_is_noop(tmp_path: Path) -> None:
    app = DeskApp(chats_root=tmp_path)

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            session_id = app._chat.session["id"]
            app.action_new_chat()
            await pilot.pause()
            await pilot.click("#new-chat")
            await pilot.pause()
            assert app._chat.session["id"] == session_id
            assert len(list(app.query("#empty"))) == 1
            assert list(app.query(RunTurn)) == []

    asyncio.run(scenario())


def test_tui_opens_saved_chat(tmp_path: Path) -> None:
    chat = empty_session()
    chat["messages"] = [{"role": "user", "content": "Hello"}]
    chat["turns"] = [
        {
            "goal": "Hello",
            "events": [["step", "step 1"]],
            "tools": ["list_store"],
            "steps": 1,
            "cost_usd": 0.0001,
            "elapsed_s": 2,
            "answer": "Hi there",
            "cited": [],
        }
    ]
    save_chat(chat, tmp_path)
    app = DeskApp(chats_root=tmp_path)

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app.action_open_chat(str(chat["id"]))
            await pilot.pause()
            turns = list(app.query(RunTurn))
            assert len(turns) == 1
            assert turns[0]._goal == "Hello"
            assert turns[0]._answer == "Hi there"
            assert app.query_one("#empty").display is False
            app.action_new_chat()
            await pilot.pause()
            assert list(app.query(RunTurn)) == []
            assert app.query_one("#empty").display is True
            assert len(list(app.query("#empty"))) == 1

    asyncio.run(scenario())


def test_long_tool_result_should_fold() -> None:
    short = "list_store\nfile /data/a.md\nfile /data/b.md"
    assert not should_fold_result(short)
    files = [f"file /data/n{i}.md" for i in range(TUI_FOLD_RESULT_LINES)]
    assert should_fold_result("\n".join(["list_store", *files]))


def test_cost_detail_line_names_both_usd_amounts() -> None:
    line = cost_detail_line(0.0001, 0.0006)
    assert "this step 0.0001 USD" in line
    assert "total 0.0006 USD" in line


def test_rename_chat_keeps_custom_title(tmp_path: Path) -> None:
    chat = empty_session()
    chat["turns"] = [{"goal": "Hello there", "answer": "Hi"}]
    save_chat(chat, tmp_path)
    renamed = rename_chat(str(chat["id"]), "Paper run", tmp_path)
    assert renamed is not None
    assert renamed["title"] == "Paper run"
    loaded = load_chat(str(chat["id"]), tmp_path)
    assert loaded is not None
    loaded["turns"].append({"goal": "Later", "answer": "ok"})
    save_chat(loaded, tmp_path)
    again = load_chat(str(chat["id"]), tmp_path)
    assert again is not None
    assert again["title"] == "Paper run"


def test_delete_chat_removes_file(tmp_path: Path) -> None:
    chat = empty_session()
    chat["turns"] = [{"goal": "Hello", "answer": "Hi"}]
    save_chat(chat, tmp_path)
    assert delete_chat(str(chat["id"]), tmp_path) is True
    assert load_chat(str(chat["id"]), tmp_path) is None
    assert list_chats(tmp_path) == []


def test_tui_rename_and_delete_chat(tmp_path: Path) -> None:
    chat = empty_session()
    chat["messages"] = [{"role": "user", "content": "Hello"}]
    chat["turns"] = [
        {
            "goal": "Hello",
            "events": [],
            "tools": [],
            "steps": 1,
            "cost_usd": 0.0001,
            "elapsed_s": 1,
            "answer": "Hi",
            "cited": [],
        }
    ]
    save_chat(chat, tmp_path)
    app = DeskApp(chats_root=tmp_path)

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app.action_open_chat(str(chat["id"]))
            await pilot.pause()
            app.action_rename_chat()
            field = app.query_one("#goal", GoalInput)
            field.value = "Paper run"
            await pilot.press("enter")
            await pilot.pause()
            listing = app.query_one("#chat-list", OptionList)
            prompt = str(listing.get_option_at_index(0).prompt)
            assert "Paper run" in prompt
            assert "\n" in prompt
            loaded = load_chat(str(chat["id"]), tmp_path)
            assert loaded is not None
            assert loaded["title"] == "Paper run"
            app.action_delete_chat()
            await pilot.press("y")
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            assert load_chat(str(chat["id"]), tmp_path) is None
            assert list(app.query(RunTurn)) == []

    asyncio.run(scenario())


def test_reopened_chat_freezes_worked_timer(tmp_path: Path) -> None:
    chat = empty_session()
    chat["messages"] = [{"role": "user", "content": "Hello"}]
    chat["turns"] = [
        {
            "goal": "Hello",
            "events": [["stop", "stop  completed"]],
            "tools": [],
            "steps": 1,
            "cost_usd": 0.0001,
            "elapsed_s": 1.17,
            "answer": "Hi",
            "cited": [],
        }
    ]
    save_chat(chat, tmp_path)
    app = DeskApp(chats_root=tmp_path)

    async def scenario() -> None:
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            app.action_open_chat(str(chat["id"]))
            await pilot.pause()
            turn = app.query_one(RunTurn)
            title = str(turn.query_one(".work-fold").title)
            assert turn._clock_on is False
            assert turn._timer is None
            assert "1.1s" in title
            await pilot.pause(0.3)
            assert str(turn.query_one(".work-fold").title) == title

    asyncio.run(scenario())


def test_resave_does_not_make_an_older_chat_newer(tmp_path: Path) -> None:
    older = empty_session()
    older["prompted_at"] = "2026-11-07T10:00:00.000000000+00:00"
    older["turns"] = [{"goal": "Older", "answer": "a"}]
    older["messages"] = [{"role": "user", "content": "Older"}]
    save_chat(older, tmp_path)
    newer = empty_session()
    newer["prompted_at"] = "2026-11-07T12:00:00.000000000+00:00"
    newer["turns"] = [{"goal": "Newer", "answer": "b"}]
    newer["messages"] = [{"role": "user", "content": "Newer"}]
    save_chat(newer, tmp_path)
    loaded = load_chat(str(older["id"]), tmp_path)
    assert loaded is not None
    loaded.pop("prompted_at", None)
    save_chat(loaded, tmp_path)
    titles = [item["title"] for item in list_chats(tmp_path)]
    assert titles == ["Newer", "Older"]
    note_prompt(loaded)
    save_chat(loaded, tmp_path)
    titles = [item["title"] for item in list_chats(tmp_path)]
    assert titles == ["Older", "Newer"]


def test_chat_list_prompt_clips_to_two_lines() -> None:
    prompt = chat_list_prompt(
        "Use the existing notes to describe a new mario kart level",
        "2026-11-07T13:51:00.000000000+00:00",
        current=False,
    )
    lines = prompt.plain.splitlines()
    assert len(lines) == 2
    assert len(lines[0]) <= CHAT_TITLE_CHARS
    assert lines[0].endswith("…")
    assert lines[1].strip()


def test_settings_escape_closes_and_shows_mcp(tmp_path: Path) -> None:
    app = DeskApp(chats_root=tmp_path)

    async def scenario() -> None:
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            assert list(app.query("#mcp-toggle")) == []
            assert list(app.query("#settings")) == []
            app.action_settings()
            await pilot.pause()
            screen = app.screen
            close = screen.query_one("#settings-close", Button)
            assert close.region.bottom <= app.size.height
            connect = str(screen.query_one("#mcp-connect", Static).render())
            assert desk_endpoint() in connect
            screen.query_one("#provider", Select).value = PROVIDER_CUSTOM
            await pilot.pause()
            model = screen.query_one("#custom-model", Input)
            fields = screen.query_one("#fields-custom")
            scroll = screen.query_one("#settings-scroll", VerticalScroll)
            assert fields.region.y <= model.region.y
            assert model.region.bottom <= fields.region.bottom
            assert scroll.max_scroll_y > 0
            scroll.scroll_to_widget(model, animate=False)
            await pilot.pause()
            assert scroll.region.y <= model.region.y < scroll.region.bottom
            await pilot.press("escape")
            await pilot.pause()
            assert len(app.screen_stack) == 1

    asyncio.run(scenario())


def test_tui_shows_toolbar_and_attachment(tmp_path: Path) -> None:
    app = DeskApp(chats_root=tmp_path)

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            bar = app.query_one("#menubar")
            assert bar.size.height >= 1
            agentic = app.query_one("#menu-agentic")
            edit = app.query_one("#menu-edit")
            attach = app.query_one("#attach")
            goal = app.query_one("#goal")
            assert agentic.region.height >= 1
            assert edit.region.height >= 1
            assert app.query_one("#app-title")
            assert attach.region.x > goal.region.x
            assert attach.region.height >= 1
            app._edit_picked("copy")
            app._edit_picked("cut")

    asyncio.run(scenario())


def test_save_session_writes_json(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "session.json"
    save_session([{"role": "user", "content": "x"}], [], path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["messages"][0]["role"] == "user"
    assert payload["turns"] == []


def test_unwrap_goal_round_trips_the_wrapped_goal(tmp_path: Path) -> None:
    from agent_project.agent import unwrap_goal
    from agent_project.consts import GOAL_PREFIX, MOUNTS_PREFIX
    from agent_project.mounts import Mount, Store

    store = Store([Mount("/data", tmp_path)])
    mounts = ", ".join(store.virtual_roots)
    for goal in ("test", "line one\nline two"):
        wrapped = f"{GOAL_PREFIX}{goal}{MOUNTS_PREFIX}{mounts}"
        assert unwrap_goal(wrapped) == goal
    with_files = f"{GOAL_PREFIX}test{MOUNTS_PREFIX}{mounts}\n- /data/a.txt"
    assert unwrap_goal(with_files) == "test"
    assert unwrap_goal("plain words") == "plain words"


def test_a_chat_with_messages_and_no_turns_is_listed_by_the_user_text(
    tmp_path: Path,
) -> None:
    from agent_project.agent import _goal_text
    from agent_project.mounts import Mount, Store

    session = empty_session()
    wrapped = _goal_text("test", Store([Mount("/data", tmp_path)]), [], True)
    session["messages"] = [{"role": "user", "content": wrapped}]
    save_chat(session, tmp_path)
    assert [item["title"] for item in list_chats(tmp_path)] == ["test"]
