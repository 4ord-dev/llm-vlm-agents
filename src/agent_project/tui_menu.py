"""Small popup lists for the Agentic and Edit menus."""

from textual import events
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option


class PopupMenu(ModalScreen[str | None]):
    """One option list. Esc or click outside cancels."""

    CSS = """
    PopupMenu {
        align: left top;
        background: #000000 1%;
    }
    #menu-box {
        width: 28;
        height: auto;
        margin: 1 2;
        background: #1a1a1a;
        border: solid #c8c8c8;
    }
    #menu-title { height: 1; color: #8a8a8a; padding: 0 1; }
    #menu-list {
        border: none;
        height: auto;
        padding: 0;
    }
    """

    def __init__(self, title: str, options: list[tuple[str, str]]) -> None:
        super().__init__()
        self._title = title
        self._options = options

    def compose(self) -> ComposeResult:
        with Vertical(id="menu-box"):
            yield Static(self._title, id="menu-title")
            yield OptionList(id="menu-list")

    def on_mount(self) -> None:
        listing = self.query_one("#menu-list", OptionList)
        for option_id, label in self._options:
            listing.add_option(Option(label, id=option_id))

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(event.option.id)

    def on_click(self, event: events.Click) -> None:
        if self._inside_menu(event.screen_x, event.screen_y):
            return
        event.stop()
        self.dismiss(None)

    def on_key(self, event) -> None:
        if event.key == "escape":
            event.stop()
            self.dismiss(None)

    def _inside_menu(self, screen_x: int, screen_y: int) -> bool:
        widget, _style = self.get_widget_at(screen_x, screen_y)
        if widget is None:
            return False
        box = self.query_one("#menu-box")
        return box in widget.ancestors_with_self
