"""Prove PageUp, mouse wheel, and follow-scroll on the real input path."""

import asyncio
from pathlib import Path

from textual.events import MouseScrollDown, MouseScrollUp
from textual.widget import Widget

from agent_project.session import empty_session, save_chat
from agent_project.tui import ChatScroll, DeskApp, GoalInput, RunTurn

_TERM = (120, 24)
_TURNS = 10
_LINES = 16


def _long_turn(index: int) -> dict:
    body = "\n".join(f"line {index}-{n} of a long reply" for n in range(_LINES))
    return {
        "goal": f"Prompt {index} " + "word " * 8,
        "events": [["step", f"step {index}"]],
        "tools": [],
        "steps": 1,
        "cost_usd": 0.0001,
        "elapsed_s": 1,
        "answer": body,
        "cited": [],
    }


def _seed_chat(tmp_path: Path, turns: int = _TURNS) -> str:
    chat = empty_session()
    chat["messages"] = [{"role": "user", "content": "hello"}]
    chat["turns"] = [_long_turn(index) for index in range(turns)]
    save_chat(chat, tmp_path)
    return str(chat["id"])


async def _open_overflowing_chat(
    app: DeskApp, pilot, session_id: str
) -> ChatScroll:
    app.action_open_chat(session_id)
    await pilot.pause()
    box = app.query_one("#transcript", ChatScroll)
    assert list(app.query(RunTurn))
    await pilot.pause()
    assert box.max_scroll_y > 0, (
        f"transcript does not overflow: size={box.size} "
        f"virtual={box.virtual_size} max_scroll_y={box.max_scroll_y}"
    )
    box.scroll_end(animate=False, immediate=True)
    await pilot.pause()
    return box


def _forward_wheel(app: DeskApp, widget: Widget, *, up: bool) -> None:
    region = widget.region
    x = region.x + max(region.width // 2, 0)
    y = region.y + max(region.height // 2, 0)
    cls = MouseScrollUp if up else MouseScrollDown
    event = cls(
        widget,
        x,
        y,
        0,
        0,
        0,
        False,
        False,
        False,
        screen_x=x,
        screen_y=y,
    )
    app.screen._forward_event(event)


def test_pageup_with_input_focused(tmp_path: Path) -> None:
    session_id = _seed_chat(tmp_path)
    app = DeskApp(chats_root=tmp_path)

    async def scenario() -> None:
        async with app.run_test(size=_TERM) as pilot:
            await pilot.pause()
            box = await _open_overflowing_chat(app, pilot, session_id)
            field = app.query_one("#goal", GoalInput)
            field.focus()
            await pilot.pause()
            assert app.focused is field
            bottom = box.scroll_y
            assert bottom > 0
            await pilot.press("pageup")
            await pilot.pause()
            assert box.scroll_y < bottom, (
                f"pageup with input focused did not move: "
                f"before={bottom} after={box.scroll_y}"
            )
            assert box._scroll_required or not box.is_vertical_scroll_end
            assert app._follow_chat is False
            stuck = box.scroll_y
            app._scroll_chat()
            await pilot.pause()
            assert box.scroll_y == stuck, (
                f"auto-follow yanked the view back: {stuck} -> {box.scroll_y}"
            )
            await pilot.press("pagedown")
            await pilot.pause()
            assert box.scroll_y > stuck

    asyncio.run(scenario())


def test_wheel_on_input_moves_transcript(tmp_path: Path) -> None:
    session_id = _seed_chat(tmp_path)
    app = DeskApp(chats_root=tmp_path)

    async def scenario() -> None:
        async with app.run_test(size=_TERM) as pilot:
            await pilot.pause()
            box = await _open_overflowing_chat(app, pilot, session_id)
            field = app.query_one("#goal", GoalInput)
            field.focus()
            await pilot.pause()
            bottom = box.scroll_y
            _forward_wheel(app, field, up=True)
            await pilot.pause()
            assert box.scroll_y < bottom, (
                f"wheel on input did not move transcript: "
                f"before={bottom} after={box.scroll_y} field={field.region}"
            )
            assert app._follow_chat is False
            stuck = box.scroll_y
            _forward_wheel(app, field, up=False)
            await pilot.pause()
            assert box.scroll_y > stuck
            box.scroll_end(animate=False, immediate=True)
            await pilot.pause()
            app._sync_follow()
            assert app._follow_chat is True
            app._scroll_chat()
            await pilot.pause()
            assert box.is_vertical_scroll_end

    asyncio.run(scenario())


def test_wheel_on_transcript_moves_and_repaints(tmp_path: Path) -> None:
    session_id = _seed_chat(tmp_path)
    app = DeskApp(chats_root=tmp_path)

    async def scenario() -> None:
        async with app.run_test(size=_TERM) as pilot:
            await pilot.pause()
            box = await _open_overflowing_chat(app, pilot, session_id)
            bottom = box.scroll_y
            box._scroll_required = False
            _forward_wheel(app, box, up=True)
            await pilot.pause()
            assert box.scroll_y < bottom, (
                f"wheel on transcript did not move: "
                f"before={bottom} after={box.scroll_y} box={box.region}"
            )
            assert app._follow_chat is False
            box.scroll_up(animate=False, immediate=True)
            assert box._scroll_required, "scroll did not request a transcript repaint"

    asyncio.run(scenario())


def test_follow_returns_only_at_bottom(tmp_path: Path) -> None:
    session_id = _seed_chat(tmp_path)
    app = DeskApp(chats_root=tmp_path)

    async def scenario() -> None:
        async with app.run_test(size=_TERM) as pilot:
            await pilot.pause()
            box = await _open_overflowing_chat(app, pilot, session_id)
            app.action_chat_up()
            await pilot.pause()
            assert app._follow_chat is False
            app._scroll_chat()
            await pilot.pause()
            assert not box.is_vertical_scroll_end
            box.scroll_end(animate=False, immediate=True)
            await pilot.pause()
            app._sync_follow()
            assert app._follow_chat is True
            app._scroll_chat()
            await pilot.pause()
            assert box.is_vertical_scroll_end

    asyncio.run(scenario())
