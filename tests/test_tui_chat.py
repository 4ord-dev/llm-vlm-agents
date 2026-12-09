"""TUI pilot: send a goal and see the answer, mock and fake local backend."""

import asyncio
import threading
from pathlib import Path

import pytest
from fake_openai import MODEL, fake_server, reply

from agent_project.consts import PROVIDER_LOCAL
from agent_project.llm import MockClient
from agent_project.settings import load_settings
from agent_project.settings_tui import SettingsScreen
from agent_project.tui import DeskApp

_ATTEMPTS = 300
_PAUSE_S = 0.02
_BLOCK_S = 10.0


async def _send(app: DeskApp, pilot, text: str) -> dict:
    await pilot.click("#goal")
    await pilot.press(*text, "enter")
    for _ in range(_ATTEMPTS):
        await asyncio.sleep(_PAUSE_S)
        await pilot.pause()
        if app._turns and app._turns[0].snapshot().get("answer"):
            break
    return app._turns[0].snapshot()


def test_tui_turn_with_mock_client(tmp_path: Path) -> None:
    app = DeskApp(chats_root=tmp_path)

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            app._chat._client = MockClient([{"text": "Hello from mock."}])
            turn = await _send(app, pilot, "hi")
            assert turn["answer"] == "Hello from mock."
            assert app._chat.busy is False

    asyncio.run(scenario())


def test_tui_turn_with_fake_local_backend(tmp_path: Path) -> None:
    app = DeskApp(chats_root=tmp_path)
    with fake_server([reply("Local answer.")]) as (base, received):
        settings = load_settings(env_path=tmp_path / "x.env", project_root=tmp_path)
        settings.provider = PROVIDER_LOCAL
        settings.local_base = base
        settings.local_model = MODEL
        app._chat.set_settings(settings)

        async def scenario() -> None:
            async with app.run_test(size=(120, 40)) as pilot:
                turn = await _send(app, pilot, "hi")
                assert turn["answer"] == "Local answer."

        asyncio.run(scenario())
    assert received[0]["model"] == MODEL


class _BlockingClient:
    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()

    def complete(self, messages, tools=None) -> dict:
        self.started.set()
        self.release.wait(_BLOCK_S)
        call = {"id": "1", "name": "list_store", "arguments": "{}"}
        return {"text": "", "tool_calls": [call]}


async def _until(pilot, condition) -> None:
    for _ in range(_ATTEMPTS):
        await asyncio.sleep(_PAUSE_S)
        await pilot.pause()
        if condition():
            return
    raise AssertionError("timed out")


@pytest.mark.slow
def test_escape_cancels_run_and_second_press_quits(tmp_path: Path, monkeypatch) -> None:
    app = DeskApp(chats_root=tmp_path)
    quits: list[bool] = []
    monkeypatch.setattr(app, "action_quit", lambda: quits.append(True))
    client = _BlockingClient()

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            app._chat._client = client
            await pilot.click("#goal")
            await pilot.press(*"go", "enter")
            await _until(pilot, client.started.is_set)
            await pilot.press("escape")
            assert quits == [] and app._cancelling is True
            client.release.set()
            await _until(pilot, lambda: not app._chat.busy)
            answer = app._turns[0].snapshot()["answer"]
            assert "cancelled" in answer
            assert app._cancelling is False

    asyncio.run(scenario())

    app2 = DeskApp(chats_root=tmp_path / "second")
    quits2: list[bool] = []
    monkeypatch.setattr(app2, "action_quit", lambda: quits2.append(True))
    client2 = _BlockingClient()

    async def scenario2() -> None:
        async with app2.run_test(size=(120, 40)) as pilot:
            app2._chat._client = client2
            await pilot.click("#goal")
            await pilot.press(*"go", "enter")
            await _until(pilot, client2.started.is_set)
            await pilot.press("escape")
            await pilot.press("escape")
            assert quits2 == [True]
            client2.release.set()
            await _until(pilot, lambda: not app2._chat.busy)

    asyncio.run(scenario2())


def test_input_stays_responsive_during_long_run(tmp_path: Path) -> None:
    app = DeskApp(chats_root=tmp_path)
    client = _BlockingClient()

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            app._chat._client = client
            await pilot.click("#goal")
            await pilot.press(*"go", "enter")
            await _until(pilot, client.started.is_set)
            await pilot.press(*"next")
            assert app.query_one("#goal").value == "next"
            status = str(app.query_one("#status").render())
            assert "Esc stops" in status and "step 1/" in status
            client.release.set()
            await _until(pilot, lambda: not app._chat.busy)

    asyncio.run(scenario())


def test_error_panel_and_retry_key(tmp_path: Path) -> None:
    app = DeskApp(chats_root=tmp_path)

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            app._chat._client = MockClient([])
            await pilot.click("#goal")
            await pilot.press(*"hi", "enter")
            await _until(pilot, lambda: app._failed)
            assert app._turns[0].snapshot()["answer"]
            app._chat._client = MockClient([{"text": "ok now"}])
            await pilot.press("r")
            await _until(pilot, lambda: not app._failed and not app._chat.busy)
            assert len(app._turns) == 1
            assert app._turns[0].snapshot()["answer"] == "ok now"
            assert app._chat.messages[-1]["content"] == "ok now"

    asyncio.run(scenario())


def test_settings_test_connection_button(tmp_path: Path) -> None:
    app = DeskApp(chats_root=tmp_path)
    with fake_server([], models=[MODEL]) as (base, _received):
        settings = load_settings(env_path=tmp_path / "x.env", project_root=tmp_path)
        settings.provider = PROVIDER_LOCAL
        settings.local_base = base
        settings.local_model = MODEL

        async def scenario() -> None:
            async with app.run_test(size=(120, 50)) as pilot:
                await app.push_screen(SettingsScreen(settings))
                await pilot.pause()
                await pilot.click("#settings-test")
                await _until(
                    pilot,
                    lambda: (
                        "Connected"
                        in str(app.screen.query_one("#settings-error").render())
                    ),
                )

        asyncio.run(scenario())


def test_tui_settings_save_is_persisted(tmp_path: Path) -> None:
    from agent_project.settings_store import settings_path

    app = DeskApp(chats_root=tmp_path)
    saved = load_settings(env_path=tmp_path / "x.env", project_root=tmp_path)
    saved.max_tokens = 321

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)):
            app._apply_settings(saved)

    asyncio.run(scenario())
    assert '"max_tokens": 321' in settings_path().read_text(encoding="utf-8")
