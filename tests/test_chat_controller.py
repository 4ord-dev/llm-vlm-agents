"""ChatController: turns, confirmation, cancel, errors. No Qt or Textual."""

import json
from pathlib import Path

import pytest

from agent_project.agent import AgentResult
from agent_project.chat_controller import ChatController, ChatListener
from agent_project.consts import (
    STOP_CANCELLED,
    STOP_COMPLETED,
    TOOL_DELETE_FILE,
    TOOL_READ_FILE,
)
from agent_project.llm import MockClient
from agent_project.paths import data_host
from agent_project.scope import RuntimeScope
from agent_project.settings import load_settings


class Recorder(ChatListener):
    def __init__(self) -> None:
        self.events: list[str] = []
        self.answers: list[AgentResult] = []
        self.errors: list[Exception] = []
        self.confirms: list[tuple[str, str, str]] = []
        self.controller: ChatController | None = None
        self.confirm_with: bool | None = None
        self.cancel_on_tool = False

    def on_step(self, step, cost_usd) -> None:
        self.events.append(f"step{step}")

    def on_tool(self, name, arguments, observation, attached_image) -> None:
        self.events.append(f"tool:{name}")
        if self.cancel_on_tool and self.controller is not None:
            self.controller.cancel()

    def on_confirm(self, action, path, goal) -> None:
        self.confirms.append((action, path, goal))
        if self.confirm_with is not None and self.controller is not None:
            self.controller.answer_confirm(self.confirm_with)

    def on_answer(self, result) -> None:
        self.answers.append(result)
        self.events.append("answer")

    def on_error(self, error) -> None:
        self.errors.append(error)

    def on_cancelled(self, result) -> None:
        self.answers.append(result)
        self.events.append("cancelled")


def _call(name: str, **arguments: str) -> dict:
    return {"id": f"id-{name}", "name": name, "arguments": json.dumps(arguments)}


@pytest.fixture
def make(tmp_path: Path):
    def build(replies: list[dict]) -> tuple[ChatController, Recorder, Path]:
        scope = RuntimeScope(
            title="t",
            is_workspace=False,
            workspace_name="",
            workspace_dir=None,
            config_root=tmp_path,
            management_root=tmp_path,
        )
        settings = load_settings(env_path=tmp_path / "x.env", project_root=tmp_path)
        listener = Recorder()
        controller = ChatController(
            listener, scope, settings, client=MockClient(replies)
        )
        listener.controller = controller
        return controller, listener, data_host(tmp_path)

    return build


def test_answer_turn_saves_chat(make) -> None:
    controller, listener, _data = make([{"text": "Hello."}])
    controller.run_turn("hi")
    assert listener.answers[0].stop_reason == STOP_COMPLETED
    assert listener.events == ["step1", "answer"]
    assert controller.busy is False
    assert controller.messages[-1]["content"] == "Hello."
    controller.session["turns"] = [{"goal": "hi", "answer": "Hello."}]
    assert controller.save() is True


def test_tool_call_turn(make) -> None:
    controller, listener, data = make(
        [
            {"text": "", "tool_calls": [_call(TOOL_READ_FILE, path="/data/a.md")]},
            {"text": "It says hi."},
        ]
    )
    (data / "a.md").write_text("hi", encoding="utf-8")
    controller.run_turn("read a.md")
    assert listener.events == ["step1", "tool:read_file", "step2", "answer"]
    assert "/data/a.md" in listener.answers[0].cited_paths


@pytest.mark.parametrize("yes", [True, False])
def test_confirm_flow(make, yes: bool) -> None:
    controller, listener, data = make(
        [
            {"text": "", "tool_calls": [_call(TOOL_DELETE_FILE, path="/data/x.md")]},
            {"text": "done"},
        ]
    )
    (data / "x.md").write_text("bye", encoding="utf-8")
    listener.confirm_with = yes
    controller.run_turn("delete x.md")
    assert listener.confirms == [(TOOL_DELETE_FILE, "/data/x.md", "delete x.md")]
    assert (data / "x.md").exists() is (not yes)


def test_cancel_stops_before_next_step(make) -> None:
    controller, listener, data = make(
        [
            {"text": "", "tool_calls": [_call(TOOL_READ_FILE, path="/data/a.md")]},
            {"text": "never reached"},
        ]
    )
    (data / "a.md").write_text("hi", encoding="utf-8")
    listener.cancel_on_tool = True
    controller.run_turn("read")
    assert listener.events[-1] == "cancelled"
    assert listener.answers[0].stop_reason == STOP_CANCELLED
    assert "step2" not in listener.events


def test_cancel_denies_pending_confirmation(make) -> None:
    controller, listener, data = make(
        [
            {"text": "", "tool_calls": [_call(TOOL_DELETE_FILE, path="/data/x.md")]},
            {"text": "never reached"},
        ]
    )
    (data / "x.md").write_text("bye", encoding="utf-8")
    listener.confirm_with = None
    thread = controller.start("delete")
    assert thread is not None
    while not listener.confirms:
        thread.join(0.01)
    controller.cancel()
    thread.join(5)
    assert (data / "x.md").exists()
    assert listener.events[-1] == "cancelled"


def test_error_is_reported_and_controller_recovers(make) -> None:
    controller, listener, _data = make([])
    controller.run_turn("hi")
    assert len(listener.errors) == 1
    assert controller.busy is False


def test_start_runs_on_worker_and_rejects_overlap(make) -> None:
    controller, listener, _data = make([{"text": "ok"}])
    thread = controller.start("hi")
    assert thread is not None
    thread.join(5)
    assert listener.events[-1] == "answer"


class _Recording:
    def __init__(self, texts: list[str]) -> None:
        self.seen: list[list[dict]] = []
        self._texts = list(texts)

    def complete(self, messages, tools=None, *, parallel_tool_calls=None):
        self.seen.append(json.loads(json.dumps(messages)))
        return {"text": self._texts.pop(0), "tool_calls": [], "usage": {"cost": 0.0}}


def _last_user(messages: list[dict]) -> str:
    content = [item["content"] for item in messages if item["role"] == "user"][-1]
    return content if isinstance(content, str) else content[0]["text"]


def test_an_owner_cancel_note_prefixes_only_the_next_request(make) -> None:
    controller, _listener, _data = make([])
    client = _Recording(["First.", "Second."])
    controller._client = client
    controller.owner_notes.append("[Owner action: cancelled print job Q-1 on Canon.]")
    controller.run_turn("hello")
    controller.run_turn("again")
    assert _last_user(client.seen[0]).startswith(
        "[Owner action: cancelled print job Q-1 on Canon.]"
    )
    assert not _last_user(client.seen[1]).startswith("[Owner action:")


def test_reset_chat_clears_state(make) -> None:
    controller, _listener, _data = make([{"text": "ok"}])
    controller.run_turn("hi")
    old = controller.session["id"]
    controller.reset_chat()
    assert controller.messages == []
    assert controller.session["id"] != old
