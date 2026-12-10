"""A restored window never keeps its title strip off every screen."""

from PySide6.QtCore import QRect

from agent_project.gui.ui_persistence import clamp_to_screens

_SCREEN = QRect(0, 25, 1440, 875)
_OTHER = QRect(1440, 25, 1920, 1055)


def test_a_top_above_the_screen_moves_down() -> None:
    fitted = clamp_to_screens(QRect(0, -28, 1180, 788), [_SCREEN])
    assert fitted.top() >= _SCREEN.top()
    assert fitted.size() == QRect(0, 0, 1180, 788).size()


def test_a_window_fully_off_screen_is_centred_on_the_primary() -> None:
    fitted = clamp_to_screens(QRect(9000, 9000, 800, 600), [_SCREEN, _OTHER])
    assert _SCREEN.contains(fitted)
    assert abs(fitted.center().x() - _SCREEN.center().x()) <= 1
    assert abs(fitted.center().y() - _SCREEN.center().y()) <= 1


def test_a_window_inside_a_screen_is_unchanged() -> None:
    rect = QRect(100, 100, 800, 600)
    assert clamp_to_screens(rect, [_SCREEN, _OTHER]) == rect


def test_a_window_on_the_second_screen_is_unchanged() -> None:
    rect = QRect(1500, 100, 800, 600)
    assert clamp_to_screens(rect, [_SCREEN, _OTHER]) == rect


def test_a_window_larger_than_the_screen_shrinks_to_it() -> None:
    fitted = clamp_to_screens(QRect(-50, -50, 3000, 2000), [_SCREEN])
    assert fitted == _SCREEN
