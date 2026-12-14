"""Design tokens for the Liquid Glass look, and the QSS generated from them.

Every colour, radius, spacing step and font size of the desktop window lives
here. Other GUI modules read tokens and never write colour literals.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor

from agent_project.consts import (
    GLASS_INTENSITY_MAX,
    GLASS_INTENSITY_MIN,
    GUI_BT_CARD_RADIUS,
)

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
    composer: int = 15
    section: int = 17
    title: int = 26


@dataclass(frozen=True)
class Layout:
    """Sizes of the window chrome."""

    rail_width: int = 64
    unsaved_dock_width: int = 88
    rail_button: int = 40
    list_panel_width: int = 280
    column_max_width: int = 760
    titlebar_min: int = 38
    list_row: int = 36
    list_max_rows: int = 6
    list_frame: int = 2
    composer_button: int = 36
    icon_size: int = 20
    chevron_px: int = 10
    spin_button_px: int = 18
    badge: int = 10
    milestones_width: int = 980
    why_card_width: int = 520
    milestones_height: int = 720
    hairline: int = 1
    tooltip_offset: int = 18
    tooltip_max_width: int = 320
    popup_margin: int = 6
    composer_fade: int = 14
    edge_fade: int = 28
    focus_ring: int = 2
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
class Motion:
    """Animation timings in milliseconds and distances in pixels."""

    fast: int = 120
    base: int = 180
    slow: int = 260
    easing: str = "OutCubic"
    rise_px: int = 8
    press_opacity: float = 0.7


@dataclass(frozen=True)
class GlassScale:
    """How the intensity slider maps to fills, strokes and native glass."""

    minimum: int = GLASS_INTENSITY_MIN
    maximum: int = GLASS_INTENSITY_MAX
    debounce_ms: int = 30
    fill_curve: float = 2.0
    stroke_boost: float = 1.6
    native_alpha_min: float = 0.35
    chrome_alpha_low: float = 0.92
    chrome_alpha_high: float = 0.70
    chrome_stroke_alpha: int = 60
    shadow_offset_y: int = 4
    shadow_alpha: int = 64
    send_hover_alpha: int = 40
    tint_alpha_clear: float = 0.07
    tint_alpha_dense: float = 0.14
    tint_gradient_alpha: int = 4
    backdrop_downscale: int = 6
    backdrop_passes: int = 3
    composer_backdrop_downscale: int = 12
    composer_backdrop_passes: int = 4
    composer_tint: Rgba = (10, 12, 18, 150)
    pill_tint: Rgba = (10, 12, 18, 150)
    composer_focus_backdrop_downscale: int = 24
    composer_focus_backdrop_passes: int = 6
    composer_focus_tint: Rgba = (6, 8, 14, 205)
    composer_focus_ms: int = 200
    glass_base_alpha: int = 28


@dataclass(frozen=True)
class FocusScale:
    """The soft hover outline and accent ring around the composer input."""

    hover_boost: float = 1.4
    ring_alpha: float = 0.6
    ring_width: float = 1.5


@dataclass
class Tokens:
    bg_top: Rgba = (24, 28, 40, 255)
    bg_bottom: Rgba = (10, 12, 18, 255)
    solid_bg: Rgba = (18, 21, 28, 255)
    glass_fill: Rgba = (255, 255, 255, 18)
    glass_fill_strong: Rgba = (255, 255, 255, 30)
    glass_fill_solid: Rgba = (40, 45, 58, 255)
    bubble_fill: Rgba = (14, 17, 26, 120)
    panel_fill: Rgba = (14, 17, 26, 105)
    glass_stroke: Rgba = (255, 255, 255, 46)
    glass_stroke_soft: Rgba = (255, 255, 255, 26)
    chrome_fill: Rgba = (14, 17, 24, 178)
    glass_tint: Rgba = (235, 242, 255, 28)
    # Shows on screen as about (52, 54, 56): the screen measured 0.81 of the value.
    glass_sleep_base: Rgba = (64, 67, 70, 255)
    chrome_stroke: Rgba = (255, 255, 255, 60)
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
    motion: Motion = Motion()
    glass: GlassScale = GlassScale()
    focus: FocusScale = FocusScale()


TOKENS = Tokens()


def mix_colors(solid: Rgba, glass: Rgba, weight: float) -> Rgba:
    """Blend two colours component by component; weight 1 is all `glass`."""
    red, green, blue, alpha = (
        round(a + (b - a) * weight) for a, b in zip(solid, glass, strict=True)
    )
    return red, green, blue, alpha


def _over(top: Rgba, bottom: Rgba) -> Rgba:
    """`top` painted over `bottom`, as one colour."""
    top_alpha = top[3] / 255
    bottom_alpha = bottom[3] / 255
    alpha = top_alpha + bottom_alpha * (1 - top_alpha)
    if alpha == 0:
        return 0, 0, 0, 0
    red, green, blue = (
        round((t * top_alpha + b * bottom_alpha * (1 - top_alpha)) / alpha)
        for t, b in zip(top[:3], bottom[:3], strict=True)
    )
    return red, green, blue, round(alpha * 255)


def apply_glass_intensity(intensity: int, tokens: Tokens = TOKENS) -> None:
    """Recompute the glass colours in place: 0 is solid, 100 the clearest glass."""
    scale = tokens.glass
    level = min(max(intensity, scale.minimum), scale.maximum) / scale.maximum
    weight = level**scale.fill_curve
    base = Tokens()
    tokens.glass_fill = mix_colors(base.glass_fill_solid, base.glass_fill, weight)
    tokens.glass_fill_strong = mix_colors(
        base.glass_fill_solid, base.glass_fill_strong, weight
    )
    tokens.bubble_fill = mix_colors(base.glass_fill_solid, base.bubble_fill, weight)
    tokens.panel_fill = mix_colors(base.glass_fill_solid, base.panel_fill, weight)
    chrome = (
        scale.chrome_alpha_low
        + (scale.chrome_alpha_high - scale.chrome_alpha_low) * level
    )
    tokens.chrome_fill = (*base.chrome_fill[:3], round(255 * chrome))
    tint = (
        scale.tint_alpha_dense
        + (scale.tint_alpha_clear - scale.tint_alpha_dense) * level
    )
    tokens.glass_tint = (*base.glass_tint[:3], round(255 * tint))
    boost = 1 + (scale.stroke_boost - 1) * (1 - level)
    tokens.glass_stroke = _scaled_alpha(base.glass_stroke, boost)
    tokens.glass_stroke_soft = _scaled_alpha(base.glass_stroke_soft, boost)


def native_alpha(intensity: int, tokens: Tokens = TOKENS) -> float:
    """alphaValue for the native glass views: weaker glass at low intensity."""
    scale = tokens.glass
    level = min(max(intensity, scale.minimum), scale.maximum) / scale.maximum
    return scale.native_alpha_min + (1 - scale.native_alpha_min) * level


def _scaled_alpha(color: Rgba, factor: float) -> Rgba:
    red, green, blue, alpha = color
    return red, green, blue, min(round(alpha * factor), 255)


def pill_radius(height: int, tokens: Tokens = TOKENS) -> int:
    """Corner radius for a fully rounded element. Qt draws square past half height."""
    return min(tokens.radii.pill, height // 2)


def _arrow_rules(size: int) -> str:
    """Chevron images for combo boxes and spin boxes (none without a GUI app)."""
    from agent_project.gui.icons import chevron_files

    files = chevron_files()
    if not files:
        return ""
    box = f"width: {size}px; height: {size}px;"
    return (
        f"QComboBox::down-arrow, QSpinBox::down-arrow "
        f"{{ image: url({files['chevron-down']}); {box} }}\n"
        f"QSpinBox::up-arrow {{ image: url({files['chevron-up']}); {box} }}"
    )


def build_qss(tokens: Tokens = TOKENS) -> str:
    """Style sheet for the whole application, generated from the tokens."""
    from agent_project.gui.stroke import install_stroke_filter

    install_stroke_filter()
    c = {
        name: qss_color(value)
        for name, value in vars(tokens).items()
        if isinstance(value, tuple)
    }
    r, s, f, lay = tokens.radii, tokens.spacing, tokens.fonts, tokens.layout
    arrows = _arrow_rules(lay.chevron_px)
    return f"""
QWidget {{
    font-size: {f.body}px;
    color: {c["text_primary"]};
}}
QDialog, QWizard {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 {c["bg_top"]}, stop:1 {c["bg_bottom"]});
}}
QDialog[glass="true"], QWizard[glass="true"], QWizardPage {{ background: transparent; }}
QDialog[glass="true"] QLineEdit, QDialog[glass="true"] QPlainTextEdit,
QDialog[glass="true"] QTextEdit, QDialog[glass="true"] QTableWidget,
QDialog[glass="true"] QTabWidget::pane, QDialog[glass="true"] QComboBox,
QDialog[glass="true"] QListWidget, QWizard[glass="true"] QLineEdit,
QWizard[glass="true"] QListWidget {{
    background: {c["chrome_fill"]};
}}
QWidget#window-root {{ background: transparent; }}
QMenuBar {{ background: transparent; color: {c["text_primary"]}; }}
QMenu {{
    background: transparent;
    border: none;
    padding: {lay.popup_margin + s.xs}px;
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
    border: 1px solid transparent;
    border-radius: {r.control}px;
    padding: {s.sm}px {s.md + 2}px;
}}
QPushButton:hover {{ background: {c["hover_fill"]}; }}
QPushButton:disabled {{ color: {c["text_muted"]}; }}
QPushButton[primary="true"] {{ background: {c["accent_fill"]}; }}
QPushButton[primary="true"]:hover {{ background: {c["accent_fill_hover"]}; }}
QPushButton[danger="true"] {{ background: {c["danger_fill"]}; color: {c["danger"]}; }}
QPushButton[danger="true"]:hover {{ background: {c["danger_stroke"]}; }}
QLabel[cellStyle], QPushButton[cellStyle] {{
    border: 1px solid transparent;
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
    background: {c["chrome_fill"]};
    border: 1px solid transparent;
    border-radius: {pill_radius(lay.pill_height)}px;
    padding: {s.xs + 2}px {s.md + 2}px;
}}
QPushButton#pill[backdrop="true"] {{
    background: transparent;
    border: 1px solid transparent;
}}
QPushButton#pill::menu-indicator {{ image: none; width: 0; }}
QPushButton#icon-button {{
    background: transparent;
    border: {lay.hairline}px solid transparent;
    border-radius: {pill_radius(lay.rail_button)}px;
    padding: 0;
    min-width: {lay.rail_button - 2 * lay.hairline}px;
    max-width: {lay.rail_button - 2 * lay.hairline}px;
    min-height: {lay.rail_button - 2 * lay.hairline}px;
    max-height: {lay.rail_button - 2 * lay.hairline}px;
}}
QPushButton#icon-button::menu-indicator {{ image: none; width: 0; }}
QPushButton#icon-button:checked {{
    background: {c["glass_fill_strong"]};
    border: 1px solid transparent;
}}
QPushButton#composer-button {{
    background: transparent;
    border: {lay.hairline}px solid transparent;
    border-radius: {pill_radius(lay.composer_button)}px;
    padding: 0;
    min-width: {lay.composer_button - 2 * lay.hairline}px;
    max-width: {lay.composer_button - 2 * lay.hairline}px;
    min-height: {lay.composer_button - 2 * lay.hairline}px;
    max-height: {lay.composer_button - 2 * lay.hairline}px;
}}
QPushButton#composer-button::menu-indicator {{ image: none; width: 0; }}
QPushButton#send {{
    background: transparent;
    border: none;
    padding: 0;
    min-width: {lay.composer_button}px;
    max-width: {lay.composer_button}px;
    min-height: {lay.composer_button}px;
    max-height: {lay.composer_button}px;
}}
QPushButton#cite {{
    background: {c["glass_fill"]};
    border: 1px solid transparent;
    border-radius: {pill_radius(lay.tag_height)}px;
    padding: {s.xs - 2}px {s.sm + 2}px;
    color: {c["accent"]};
    font-size: {f.small}px;
}}
QPushButton#cite:hover {{ background: {c["hover_fill"]}; }}
QPushButton#suggestion {{
    background: {c["glass_fill"]};
    border: 1px solid transparent;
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
    border: 1px solid transparent;
    border-radius: {r.control + 2}px;
    padding: {s.sm}px {s.md}px;
    selection-background-color: {c["selection"]};
}}
QLineEdit#search {{ border-radius: {pill_radius(lay.pill_height)}px; padding: {s.xs + 2}px {s.md + 2}px; }}
QPlainTextEdit#composer-input {{
    background: transparent;
    border: none;
    padding: 0;
    font-size: {f.composer}px;
}}
QPlainTextEdit#code {{
    background: {c["code_fill"]};
    border: 1px solid transparent;
    border-radius: {r.control}px;
}}
QCheckBox {{ spacing: {s.sm}px; }}
QTableWidget {{
    background: {c["glass_fill"]};
    gridline-color: {c["glass_stroke_soft"]};
    border-radius: {r.control}px;
    border: 1px solid transparent;
}}
QHeaderView {{ background: transparent; }}
QTableCornerButton::section {{ background: transparent; border: none; }}
QHeaderView::section {{
    background: transparent;
    color: {c["text_secondary"]};
    border: none;
    padding: {s.xs + 2}px;
}}
QLabel#hint {{ color: {c["text_secondary"]}; }}
QLabel#system-line {{ color: {c["text_secondary"]}; font-style: italic; padding: {s.xs}px {s.sm}px; }}
QLabel#page-title {{ font-size: {f.title}px; font-weight: 600; padding: {s.xs}px {s.xs}px {s.sm}px; }}
QFrame#print-card, QFrame#grant-card, QFrame#file-card {{
    background: {c["chrome_fill"]};
    border: 1px solid transparent;
    border-radius: {GUI_BT_CARD_RADIUS}px;
}}
QFrame#bt-card {{
    background: {c["chrome_fill"]};
    border: 1px solid transparent;
    border-radius: {GUI_BT_CARD_RADIUS}px;
}}
QFrame#bt-sep {{ background: {c["glass_stroke_soft"]}; border: none; }}
QPushButton#bt-row {{
    background: transparent;
    border: none;
    border-radius: 0;
    padding: 0;
    text-align: left;
}}
QWidget#bt-drawer {{ background: transparent; }}
QLabel#section-title {{ font-size: {f.section}px; font-weight: 600; }}
QLabel#greeting {{ font-size: {f.title}px; font-weight: 600; }}
QLabel#greeting-sub {{ color: {c["text_secondary"]}; font-size: {f.body + 1}px; }}
QComboBox, QSpinBox {{
    padding: {s.xs + 2}px {s.md}px;
    background: {c["glass_fill_strong"]};
    border: 1px solid transparent;
    border-radius: {r.control}px;
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: {s.xl}px;
    border: none;
    background: transparent;
}}
QSpinBox::up-button, QSpinBox::down-button {{
    subcontrol-origin: padding;
    border: none;
    background: transparent;
    width: {lay.spin_button_px}px;
}}
QSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; }}
{arrows}
QComboBox[locked="true"], QSpinBox[locked="true"] {{
    color: {c["text_primary"]};
    background: transparent;
}}
QComboBox[locked="true"]::drop-down {{ width: 0; }}
QComboBox QAbstractItemView {{
    background: {c["menu_fill"]};
    border: 1px solid transparent;
    border-radius: {r.control - 4}px;
    padding: {s.xs}px;
    outline: none;
    selection-background-color: {c["selection"]};
}}
QComboBox QAbstractItemView::item {{
    min-height: 26px;
    padding: {s.xs}px {s.sm + 2}px;
    border-radius: {r.control - 4}px;
}}
QTabWidget::pane {{
    background: {c["glass_fill"]};
    border: 1px solid transparent;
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
    border: 1px solid transparent;
    border-radius: {r.control}px;
}}
QListWidget::item {{
    padding: {s.sm}px {s.md - 2}px;
    border-radius: {r.control - 2}px;
    margin: 1px {s.xs}px;
}}
QPushButton#menu-row {{
    text-align: left;
    padding: {s.sm}px {s.md - 2}px;
    border: none;
    border-radius: {r.control - 2}px;
    background: transparent;
}}
QPushButton#menu-row:hover {{ background: {c["glass_fill"]}; }}
QPushButton#menu-row:checked {{ background: {c["glass_fill_strong"]}; }}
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
QScrollBar:horizontal {{ background: transparent; height: {s.sm + 2}px; margin: 0; }}
QScrollBar::handle:horizontal {{
    background: {c["glass_stroke"]};
    border-radius: {s.xs}px;
    min-width: {s.xl}px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
}}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QStackedWidget, QTabWidget > QWidget {{ background: transparent; }}
QWidget#transcript-host, QWidget#column {{ background: transparent; }}
QFrame#bubble-out {{
    background: {qss_color(_over(tokens.bubble_user_fill, tokens.bubble_fill))};
    border: 1px solid transparent;
    border-radius: {r.bubble}px;
}}
QFrame#bubble-in {{
    background: {c["bubble_fill"]};
    border: 1px solid transparent;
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
    border: 1px solid transparent;
    border-radius: {r.bubble}px;
}}
QFrame#attach-tile {{
    background: {c["glass_fill"]};
    border: 1px solid transparent;
    border-radius: {r.tile}px;
}}
QLabel#attach-ext {{ font-weight: 700; }}
QLabel#toast {{
    background: {c["toast_fill"]};
    border: 1px solid transparent;
    border-radius: {r.control + 2}px;
    padding: {s.sm}px {s.md + 2}px;
}}
QPushButton#toast-action {{
    background: transparent;
    color: {c["accent"]};
    font-weight: 700;
    padding: {s.xs}px {s.sm}px;
}}
QLabel#mode-hint {{ background: transparent; border: none; }}
QFrame#bubble-error {{
    background: {c["danger_fill"]};
    border: 1px solid transparent;
    border-radius: {r.bubble}px;
}}
QLabel#print-problem {{ color: {c["danger"]}; }}
QLabel#hint[tone="ok"] {{ color: {c["success"]}; }}
QLabel#hint[tone="error"] {{ color: {c["danger"]}; }}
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
QHeaderView::section {{
    background: transparent;
    color: {c["text_secondary"]};
    border: none;
    padding: {s.xs}px {s.sm}px;
}}
QTableWidget {{
    background: transparent;
    border: none;
    gridline-color: {c["glass_stroke_soft"]};
}}
QProgressBar {{
    background: {c["glass_fill"]};
    border: none;
    border-radius: {pill_radius(s.sm)}px;
    max-height: {s.sm}px;
    text-align: center;
}}
QProgressBar::chunk {{ background: {c["accent"]}; border-radius: {pill_radius(s.sm)}px; }}
QLabel#presenter-hud {{
    background: {c["accent"]};
    color: {c["bg_bottom"]};
    border-radius: {r.pill}px;
    padding: {s.xs}px {s.md}px;
    font-size: {f.small}px;
    font-weight: 600;
}}
QFrame#why-card {{
    background: {c["glass_fill"]};
    border: {lay.hairline}px solid transparent;
    border-radius: {r.bubble}px;
}}
QFrame#rail-divider {{ background: {c["text_muted"]}; border: none; }}
QLabel#dot-on {{ background: {c["success"]}; border-radius: {lay.dot // 2}px; }}
QLabel#dot-off {{ background: {c["text_muted"]}; border-radius: {lay.dot // 2}px; }}
QFrame#drop-active {{ border: 2px dashed {c["accent"]}; border-radius: {r.composer}px; }}
"""
