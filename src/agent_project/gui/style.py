"""Shared glass look for macOS, Windows, and Linux."""

GLASS_QSS = """
QWidget {
    font-family: ".AppleSystemUIFont", "Helvetica Neue", "Segoe UI", sans-serif;
    font-size: 14px;
    color: #f4f7fb;
}
QMainWindow, QDialog, QWizard {
    background: #12151c;
}
QMenuBar {
    background: rgba(22, 26, 34, 180);
    color: #f4f7fb;
    padding: 4px 8px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.12);
}
QMenuBar::item:selected { background: rgba(255, 255, 255, 0.12); border-radius: 8px; }
QMenu {
    background: rgba(24, 28, 36, 230);
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 12px;
    padding: 6px;
}
QMenu::item { padding: 6px 16px; border-radius: 8px; }
QMenu::item:selected { background: rgba(120, 170, 255, 0.22); }
QMenu::separator {
    height: 1px;
    background: rgba(255, 255, 255, 0.12);
    margin: 4px 8px;
}
QFrame#sidebar {
    background: rgba(18, 22, 30, 210);
    border-right: 1px solid rgba(255, 255, 255, 0.10);
}
QListWidget {
    background: transparent;
    border: none;
    outline: none;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 10px;
    margin: 2px 6px;
}
QListWidget::item:selected { background: rgba(255, 255, 255, 0.12); }
QPushButton {
    background: rgba(255, 255, 255, 0.10);
    border: 1px solid rgba(255, 255, 255, 0.18);
    border-radius: 12px;
    padding: 8px 14px;
    color: #f4f7fb;
}
QPushButton:hover { background: rgba(255, 255, 255, 0.16); }
QPushButton[primary="true"] { background: rgba(90, 140, 255, 0.55); }
QPushButton[primary="true"]:hover { background: rgba(90, 140, 255, 0.75); }
QPushButton:disabled { color: #7a8290; }
QLineEdit, QPlainTextEdit, QTextEdit {
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 14px;
    padding: 8px 12px;
    selection-background-color: rgba(120, 170, 255, 0.35);
}
QCheckBox { spacing: 8px; }
QTableWidget {
    background: rgba(255, 255, 255, 0.04);
    gridline-color: rgba(255, 255, 255, 0.08);
    border-radius: 12px;
    border: 1px solid rgba(255, 255, 255, 0.12);
}
QHeaderView::section {
    background: transparent;
    color: #c5ccd8;
    border: none;
    padding: 6px;
}
QLabel#hint { color: #9aa3b2; }
QComboBox {
    padding: 6px 12px;
}
QComboBox QAbstractItemView {
    background: #1c212b;
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 8px;
    padding: 4px;
    outline: none;
    selection-background-color: rgba(120, 170, 255, 0.28);
}
QComboBox QAbstractItemView::item {
    min-height: 26px;
    padding: 4px 10px;
}
QComboBox, QTabWidget::pane {
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 10px;
}
QTabBar::tab {
    padding: 8px 14px;
    color: #c5ccd8;
}
QTabBar::tab:selected { color: #f4f7fb; }
QStatusBar { color: #9aa3b2; }
QScrollArea#transcript {
    background: transparent;
    border: none;
}
QWidget#transcript-host { background: transparent; }
QFrame#bubble-out {
    background: rgba(56, 120, 220, 0.38);
    border: 1px solid rgba(140, 180, 255, 0.28);
    border-radius: 16px;
}
QFrame#bubble-in {
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 16px;
}
QLabel#bubble-title {
    color: #9aa3b2;
    font-size: 11px;
    font-weight: 600;
}
QLabel#bubble-body {
    background: transparent;
    border: none;
    color: #f4f7fb;
    padding: 0;
}
QFrame#interactive-message {
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 16px;
}
QPlainTextEdit {
    background: rgba(0, 0, 0, 0.35);
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 12px;
    color: #f4f7fb;
}
QFrame#attach-tile {
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 14px;
}
QLabel#attach-ext {
    color: #f4f7fb;
    font-weight: 700;
}
QLabel#toast {
    background: rgba(30, 34, 44, 0.92);
    border: 1px solid rgba(255, 255, 255, 0.18);
    border-radius: 14px;
    color: #f4f7fb;
    padding: 8px 14px;
}
QFrame#bubble-error {
    background: rgba(220, 70, 70, 0.22);
    border: 1px solid rgba(255, 120, 120, 0.4);
    border-radius: 16px;
}
QFrame#activity {
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 12px;
}
QToolButton#activity-header {
    background: transparent;
    border: none;
    color: #c5ccd8;
}
QLabel#activity-row { color: #9aa3b2; font-size: 12px; }
QPushButton#cite {
    background: transparent;
    border: none;
    padding: 2px 4px;
    color: #8fb8ff;
    text-decoration: underline;
}
QPushButton#stop {
    background: rgba(220, 70, 70, 0.35);
    border: 1px solid rgba(255, 120, 120, 0.5);
}
"""
