"""Fallbacks follow the user's language when the model does not get to answer."""

import json

from agent_project.agent import run_agent, system_prompt
from agent_project.consts import STOP_MAX_STEPS, STOP_MESSAGES
from agent_project.llm import MockClient
from agent_project.reply_language import LANG_EN, LANG_PL, LANG_UK, reply_language

_UK_GOAL = "Покажи файли у сховищі"
_PL_GOAL = "Dziękuję, pokaż pliki"
_RU_GOAL = "Это письмо для вас"
_DOC = {
    "path": "/data/draft.docx",
    "blocks": [{"type": "paragraph", "text": "hi"}],
}


def test_detector_cases() -> None:
    assert reply_language(_UK_GOAL) == LANG_UK
    assert reply_language("Привіт") == LANG_UK
    assert reply_language(_RU_GOAL) == LANG_EN
    assert reply_language(_PL_GOAL) == LANG_PL
    assert reply_language("hello") == LANG_EN
    assert reply_language("ok", ["Привіт, як справи"]) == LANG_UK
    assert reply_language(_RU_GOAL, ["Покажи файли"]) == LANG_UK


def test_the_system_prompt_requires_the_user_language() -> None:
    text = system_prompt(False)
    assert "Always answer in the language of the user's last message" in text
    assert "when a tool fails" in text


def test_step_limit_after_ukrainian_is_a_ukrainian_fallback(store) -> None:
    call = {
        "text": None,
        "tool_calls": [
            {
                "id": "1",
                "name": "list_store",
                "arguments": '{"path":"/data"}',
            }
        ],
        "usage": {"cost": 0},
        "finish_reason": "stop",
    }
    result = run_agent(_UK_GOAL, MockClient([call, call]), store, max_steps=1)
    assert result.stop_reason == STOP_MAX_STEPS
    assert "Зупинився" in result.answer
    assert STOP_MESSAGES[STOP_MAX_STEPS] not in result.answer


def test_a_failing_tool_is_not_an_english_final_reply(store) -> None:
    store.resolve("/data/draft.docx")[1].write_bytes(b"")
    replies = [
        {
            "text": "",
            "tool_calls": [
                {
                    "id": str(index),
                    "name": "create_document",
                    "arguments": json.dumps(_DOC),
                }
            ],
            "usage": {"cost": 0},
        }
        for index in range(4)
    ]
    result = run_agent(_UK_GOAL, MockClient(replies), store)
    assert "Stopped: the same call" not in result.answer
    assert "already exists" not in result.answer
    assert "Не вдалося" in result.answer
