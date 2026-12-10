"""Opening Usage replaces the chat; leaving brings the chat and composer back."""

from __future__ import annotations

from fake_openai import MODEL, fake_server, reply

from agent_project.consts import PROVIDER_LOCAL, SECTION_CHATS, SECTION_MENU
from agent_project.llm import OpenAICompatClient
from agent_project.usage_log import read_all

TOTAL_TOKENS = "15"
TOTAL_COLUMN = 5


def _open_usage(window) -> None:
    window.show()
    window._rail.section_button(SECTION_MENU).click()
    window._menu_panel.usage_row.click()


def test_usage_replaces_the_chat_and_chats_brings_it_back(make_window) -> None:
    window = make_window()
    _open_usage(window)
    assert window._stack.currentWidget() is window._usage
    assert window._composer.isHidden()
    window._log.clear_messages()
    assert window._stack.currentWidget() is window._usage
    window._rail.section_button(SECTION_CHATS).click()
    assert window._stack.currentWidget() is window._empty
    assert not window._composer.isHidden()


def test_new_chat_leaves_usage(make_window) -> None:
    window = make_window()
    _open_usage(window)
    window._new_chat()
    assert window._stack.currentWidget() is not window._usage
    assert not window._composer.isHidden()


def test_a_real_call_shows_up_on_the_page(make_window) -> None:
    window = make_window()
    with fake_server([reply("ok")]) as (base, _received):
        client = OpenAICompatClient(
            model=MODEL, api_key="k", base_url=base, provider=PROVIDER_LOCAL
        )
        client.complete([{"role": "user", "content": "hi"}])
    assert len(read_all()) == 1
    _open_usage(window)
    table = window._usage.table
    assert table.rowCount() == 1
    assert table.item(0, 1).text() == PROVIDER_LOCAL
    assert table.item(0, 2).text() == MODEL
    assert table.item(0, TOTAL_COLUMN).text() == TOTAL_TOKENS


def test_the_chosen_period_is_part_of_the_saved_ui(make_window) -> None:
    window = make_window()
    assert window._ui_snapshot()["usage_period"] == "week"
    window._usage._period.setCurrentIndex(0)
    assert window._ui_snapshot()["usage_period"] == "day"


def _share_titles(window) -> list[str]:
    return [action.text() for action in window._topbar._share_menu.actions()]


def test_pills_follow_the_shown_page(make_window) -> None:
    window = make_window()
    window.show()
    assert not window._topbar.model_pill.isHidden()
    assert _share_titles(window) == ["Export as Markdown…", "Export as JSON…"]
    _open_usage(window)
    assert window._topbar.model_pill.isHidden()
    assert not window._topbar.share_pill.isHidden()
    assert _share_titles(window) == ["Export CSV", "Export JSON"]
    window._rail.section_button(SECTION_CHATS).click()
    assert not window._topbar.model_pill.isHidden()
    assert _share_titles(window) == ["Export as Markdown…", "Export as JSON…"]
    _open_usage(window)
    window._new_chat()
    assert not window._topbar.model_pill.isHidden()
