"""TUI pilot: send a goal and see the answer, mock and fake local backend."""

import asyncio
from pathlib import Path

from fake_openai import MODEL, fake_server, reply

from agent_project.consts import PROVIDER_LOCAL
from agent_project.llm import MockClient
from agent_project.settings import load_settings
from agent_project.tui import DeskApp

_ATTEMPTS = 300
_PAUSE_S = 0.02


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
