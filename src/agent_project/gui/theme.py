"""Design tokens for the Liquid Glass look, and the QSS generated from them.

Every colour, radius, spacing step and font size of the desktop window lives
here. Other GUI modules read tokens and never write colour literals.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor

Rgba = tuple[int, int, int, int]


def qss_color(color: Rgba) -> str:
    """rgba() text for a style sheet."""
    red, green, blue, alpha = color
    return f"rgba({red}, {green}, {blue}, {alpha})"


def qt_color(color: Rgba) -> QColor:
    """QColor for painted surfaces."""
    return QColor(*color)


@dataclass(frozen=True)
class Radii:
    window: int = 16
    panel: int = 20
    bubble: int = 18
    pill: int = 999
    composer: int = 24
    control: int = 12
    tile: int = 14


@dataclass(frozen=True)
class Spacing:
    xs: int = 4
    sm: int = 8
    md: int = 12
    lg: int = 16
    xl: int = 24
    xxl: int = 32


@dataclass(frozen=True)
class FontSizes:
    tiny: int = 11
    small: int = 12
    body: int = 14
    title: int = 26


@dataclass(frozen=True)
class Layout:
    """Sizes of the window chrome."""

    rail_width: int = 64
    rail_button: int = 40
    list_panel_width: int = 280
    column_max_width: int = 760
    titlebar_min: int = 38
    list_row: int = 36
    list_max_rows: int = 6
    list_frame: int = 2
    send_button: int = 40
    shadow_blur: int = 14
    narrow_window: int = 900
    window_width: int = 1180
    window_height: int = 760
    dot: int = 10
    thumbnail: int = 56
    pill_height: int = 28
    chip_height: int = 32
    tag_height: int = 18


@dataclass(frozen=True)
class Tokens:
    bg_top: Rgba = (24, 28, 40, 255)
    bg_bottom: Rgba = (10, 12, 18, 255)
    solid_bg: Rgba = (18, 21, 28, 255)
    glass_fill: Rgba = (255, 255, 255, 18)
    glass_fill_strong: Rgba = (255, 255, 255, 30)
    glass_fill_solid: Rgba = (40, 45, 58, 255)
    glass_stroke: Rgba = (255, 255, 255, 46)
    glass_stroke_soft: Rgba = (255, 255, 255, 26)
    text_primary: Rgba = (244, 247, 251, 255)
    text_secondary: Rgba = (154, 163, 178, 255)
    text_muted: Rgba = (122, 130, 144, 255)
    accent: Rgba = (106, 160, 255, 255)
    accent_fill: Rgba = (70, 125, 240, 150)
    accent_fill_hover: Rgba = (90, 145, 255, 200)
    bubble_user_fill: Rgba = (56, 120, 220, 110)
    bubble_user_stroke: Rgba = (140, 180, 255, 80)
    danger: Rgba = (255, 107, 107, 255)
    danger_fill: Rgba = (220, 70, 70, 70)
    danger_stroke: Rgba = (255, 120, 120, 110)
    success: Rgba = (90, 214, 140, 255)
    shadow: Rgba = (0, 0, 0, 90)
    hover_fill: Rgba = (255, 255, 255, 36)
    selection: Rgba = (120, 170, 255, 90)
    menu_fill: Rgba = (28, 32, 42, 240)
    toast_fill: Rgba = (30, 34, 44, 235)
    code_fill: Rgba = (0, 0, 0, 90)
    radii: Radii = Radii()
    spacing: Spacing = Spacing()
    fonts: FontSizes = FontSizes()
    layout: Layout = Layout()


TOKENS = Tokens()

_FONT_FAMILY = (
    '".AppleSystemUIFont", "SF Pro Text", "Helvetica Neue", "Segoe UI", sans-serif'
)


def pill_radius(height: int, tokens: Tokens = TOKENS) -> int:
    """Corner radius for a fully rounded element. Qt draws square past half height."""
    return min(tokens.radii.pill, height // 2)


def build_qss(tokens: Tokens = TOKENS) -> str:
    """Style sheet for the whole application, generated from the tokens."""
    c = {
        name: qss_color(value)
        for name, value in vars(tokens).items()
        if isinstance(value, tuple)
    }
    r, s, f, lay = tokens.radii, tokens.spacing, tokens.fonts, tokens.layout
    return f"""
QWidget {{
    font-family: {_FONT_FAMILY};
    font-size: {f.body}px;
    color: {c["text_primary"]};
}}
QDialog, QWizard {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 {c["bg_top"]}, stop:1 {c["bg_bottom"]});
}}
QWidget#window-root {{ background: transparent; }}
QToolTip {{
    background: {c["menu_fill"]};
    color: {c["text_primary"]};
    border: 1px solid {c["glass_stroke"]};
    border-radius: {r.control}px;
    padding: {s.xs}px {s.sm}px;
}}
QMenuBar {{ background: transparent; color: {c["text_primary"]}; }}
QMenu {{
    background: {c["menu_fill"]};
    border: 1px solid {c["glass_stroke"]};
    border-radius: {r.control}px;
    padding: {s.xs + 2}px;
}}
QMenu::item {{ padding: {s.xs + 2}px {s.lg}px; border-radius: {r.control - 4}px; }}
QMenu::item:selected {{ background: {c["selection"]}; }}
QMenu::item:disabled {{ color: {c["text_muted"]}; }}
QMenu::separator {{
    height: 1px;
    background: {c["glass_stroke_soft"]};
    margin: {s.xs}px {s.sm}px;
}}
QPushButton {{
    background: {c["glass_fill_strong"]};
    border: 1px solid {c["glass_stroke"]};
    border-radius: {r.control}px;
    padding: {s.sm}px {s.md + 2}px;
}}
QPushButton:hover {{ background: {c["hover_fill"]}; }}
QPushButton:disabled {{ color: {c["text_muted"]}; }}
QPushButton[primary="true"] {{ background: {c["accent_fill"]}; }}
QPushButton[primary="true"]:hover {{ background: {c["accent_fill_hover"]}; }}
QLabel[cellStyle], QPushButton[cellStyle] {{
    border: 1px solid {c["glass_stroke_soft"]};
    border-radius: {s.xs}px;
    padding: 0;
}}
*[cellStyle="empty"] {{ background: {c["glass_fill"]}; }}
*[cellStyle="snake"] {{ background: {c["accent"]}; }}
*[cellStyle="food"] {{ background: {c["success"]}; }}
*[cellStyle="wall"] {{ background: {c["text_muted"]}; }}
*[cellStyle="hit"] {{ background: {c["danger"]}; }}
*[cellStyle="accent"] {{ background: {c["accent_fill"]}; }}
*[cellStyle="muted"] {{ background: {c["glass_fill_strong"]}; }}
QPushButton#pill {{
    border-radius: {pill_radius(lay.pill_height)}px;
    padding: {s.xs + 2}px {s.md + 2}px;
}}
QPushButton#pill::menu-indicator {{ image: none; width: 0; }}
QPushButton#icon-button {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: {pill_radius(lay.rail_button)}px;
    padding: 0;
    min-width: {lay.rail_button}px;
    max-width: {lay.rail_button}px;
    min-height: {lay.rail_button}px;
    max-height: {lay.rail_button}px;
    font-size: {f.body + 4}px;
}}
QPushButton#icon-button::menu-indicator {{ image: none; width: 0; }}
QPushButton#icon-button:hover {{ background: {c["hover_fill"]}; }}
QPushButton#icon-button:checked {{
    background: {c["glass_fill_strong"]};
    border: 1px solid {c["glass_stroke"]};
}}
QPushButton#composer-button {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: {pill_radius(lay.send_button - s.xs)}px;
    padding: 0;
    min-width: {lay.send_button - s.xs}px;
    max-width: {lay.send_button - s.xs}px;
    min-height: {lay.send_button - s.xs}px;
    max-height: {lay.send_button - s.xs}px;
    font-size: {f.body + 4}px;
}}
QPushButton#composer-button::menu-indicator {{ image: none; width: 0; }}
QPushButton#composer-button:hover {{ background: {c["hover_fill"]}; }}
QPushButton#send {{
    background: {c["text_primary"]};
    color: {c["bg_bottom"]};
    border: none;
    border-radius: {lay.send_button // 2}px;
    padding: 0;
    min-width: {lay.send_button}px;
    max-width: {lay.send_button}px;
    min-height: {lay.send_button}px;
    max-height: {lay.send_button}px;
    font-size: {f.body + 4}px;
    font-weight: 700;
}}
QPushButton#send:disabled {{ background: {c["glass_fill_strong"]}; color: {c["text_muted"]}; }}
QPushButton#send[busy="true"] {{ background: {c["danger"]}; color: {c["text_primary"]}; }}
QPushButton#cite {{
    background: {c["glass_fill"]};
    border: 1px solid {c["glass_stroke_soft"]};
    border-radius: {pill_radius(lay.tag_height)}px;
    padding: {s.xs - 2}px {s.sm + 2}px;
    color: {c["accent"]};
    font-size: {f.small}px;
}}
QPushButton#cite:hover {{ background: {c["hover_fill"]}; }}
QPushButton#suggestion {{
    background: {c["glass_fill"]};
    border: 1px solid {c["glass_stroke"]};
    border-radius: {pill_radius(lay.chip_height)}px;
    padding: {s.sm}px {s.lg}px;
}}
QPushButton#suggestion:hover {{ background: {c["hover_fill"]}; }}
QPushButton#hover-action {{
    background: transparent;
    border: none;
    color: {c["text_secondary"]};
    padding: {s.xs - 2}px {s.sm}px;
    font-size: {f.small}px;
}}
QPushButton#hover-action:hover {{ color: {c["text_primary"]}; }}
QLineEdit, QPlainTextEdit, QTextEdit {{
    background: {c["glass_fill"]};
    border: 1px solid {c["glass_stroke"]};
    border-radius: {r.control + 2}px;
    padding: {s.sm}px {s.md}px;
    selection-background-color: {c["selection"]};
}}
QLineEdit#search {{ border-radius: {pill_radius(lay.pill_height)}px; padding: {s.xs + 2}px {s.md + 2}px; }}
QPlainTextEdit#composer-input {{
    background: transparent;
    border: none;
    padding: {s.xs}px {s.xs}px;
}}
QPlainTextEdit#code {{
    background: {c["code_fill"]};
    border: 1px solid {c["glass_stroke_soft"]};
    border-radius: {r.control}px;
}}
QCheckBox {{ spacing: {s.sm}px; }}
QTableWidget {{
    background: {c["glass_fill"]};
    gridline-color: {c["glass_stroke_soft"]};
    border-radius: {r.control}px;
    border: 1px solid {c["glass_stroke_soft"]};
}}
QHeaderView::section {{
    background: transparent;
    color: {c["text_secondary"]};
    border: none;
    padding: {s.xs + 2}px;
}}
QLabel#hint {{ color: {c["text_secondary"]}; }}
QLabel#greeting {{ font-size: {f.title}px; font-weight: 600; }}
QLabel#greeting-sub {{ color: {c["text_secondary"]}; font-size: {f.body + 1}px; }}
QComboBox {{
    padding: {s.xs + 2}px {s.md}px;
    background: {c["glass_fill_strong"]};
    border: 1px solid {c["glass_stroke"]};
    border-radius: {r.control}px;
}}
QComboBox QAbstractItemView {{
    background: {c["menu_fill"]};
    border: 1px solid {c["glass_stroke"]};
    border-radius: {r.control - 4}px;
    padding: {s.xs}px;
    outline: none;
    selection-background-color: {c["selection"]};
}}
QComboBox QAbstractItemView::item {{ min-height: 26px; padding: {s.xs}px {s.sm + 2}px; }}
QTabWidget::pane {{
    background: {c["glass_fill"]};
    border: 1px solid {c["glass_stroke_soft"]};
    border-radius: {r.control}px;
}}
QTabBar {{ background: transparent; }}
QTabBar::tab {{
    background: transparent;
    padding: {s.sm}px {s.md + 2}px;
    color: {c["text_secondary"]};
    border: none;
}}
QTabBar::tab:selected {{ color: {c["text_primary"]}; border-bottom: 2px solid {c["accent"]}; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget#card-list {{
    background: {c["glass_fill"]};
    border: 1px solid {c["glass_stroke_soft"]};
    border-radius: {r.control}px;
}}
QListWidget::item {{
    padding: {s.sm}px {s.md - 2}px;
    border-radius: {r.control - 2}px;
    margin: 1px {s.xs}px;
}}
QListWidget::item:selected {{ background: {c["glass_fill_strong"]}; }}
QListWidget::item:hover:!selected {{ background: {c["glass_fill"]}; }}
QScrollBar:vertical {{ background: transparent; width: {s.sm + 2}px; margin: 0; }}
QScrollBar::handle:vertical {{
    background: {c["glass_stroke"]};
    border-radius: {s.xs}px;
    min-height: {s.xl}px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QStackedWidget, QTabWidget > QWidget {{ background: transparent; }}
QWidget#transcript-host, QWidget#column {{ background: transparent; }}
QFrame#bubble-out {{
    background: {c["bubble_user_fill"]};
    border: 1px solid {c["bubble_user_stroke"]};
    border-radius: {r.bubble}px;
}}
QFrame#bubble-in {{
    background: {c["glass_fill"]};
    border: 1px solid {c["glass_stroke_soft"]};
    border-radius: {r.bubble}px;
}}
QLabel#bubble-title {{
    color: {c["text_secondary"]};
    font-size: {f.tiny}px;
    font-weight: 600;
}}
QLabel#bubble-body {{
    background: transparent;
    border: none;
    padding: 0;
}}
QFrame#interactive-message {{
    background: {c["glass_fill"]};
    border: 1px solid {c["glass_stroke_soft"]};
    border-radius: {r.bubble}px;
}}
QFrame#attach-tile {{
    background: {c["glass_fill"]};
    border: 1px solid {c["glass_stroke"]};
    border-radius: {r.tile}px;
}}
QLabel#attach-ext {{ font-weight: 700; }}
QLabel#toast {{
    background: {c["toast_fill"]};
    border: 1px solid {c["glass_stroke"]};
    border-radius: {r.control + 2}px;
    padding: {s.sm}px {s.md + 2}px;
}}
QFrame#bubble-error {{
    background: {c["danger_fill"]};
    border: 1px solid {c["danger_stroke"]};
    border-radius: {r.bubble}px;
}}
QFrame#activity {{ background: transparent; border: none; }}
QToolButton#activity-header {{
    background: transparent;
    border: none;
    color: {c["text_secondary"]};
    font-size: {f.small}px;
}}
QToolButton#activity-header:hover {{ color: {c["text_primary"]}; }}
QLabel#activity-row {{ color: {c["text_secondary"]}; font-size: {f.small}px; }}
QLabel#group-header {{
    color: {c["text_secondary"]};
    font-size: {f.tiny}px;
    font-weight: 600;
    padding: 0 {s.xs}px;
}}
QLabel#dot-on {{ background: {c["success"]}; border-radius: {lay.dot // 2}px; }}
QLabel#dot-off {{ background: {c["text_muted"]}; border-radius: {lay.dot // 2}px; }}
QFrame#drop-active {{ border: 2px dashed {c["accent"]}; border-radius: {r.composer}px; }}
"""


GLASS_QSS = build_qss()
