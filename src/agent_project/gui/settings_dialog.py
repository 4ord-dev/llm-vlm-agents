"""Desktop Settings: provider, mounts, desk MCP, and extra MCP servers."""

from __future__ import annotations

import json
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from agent_project.connection import check_connection
from agent_project.consts import (
    GUI_APPEARANCE_TAB,
    GUI_COMBO_POPUP_MIN_WIDTH,
    GUI_DEVICES_TAB,
    GUI_GLASS_INTENSITY_LABEL,
    GUI_INPUT_MIN_WIDTH,
    GUI_LOCKED_PLACEHOLDER,
    GUI_NO_MCP_SERVERS,
    GUI_NO_MOUNTS,
    GUI_REDUCE_MOTION_LABEL,
    GUI_REDUCE_TRANSPARENCY_NOTE,
    GUI_SETTINGS_HEIGHT,
    GUI_SETTINGS_TITLE,
    GUI_SETTINGS_WIDTH,
    LOCAL_DEFAULT_BASE,
    MCP_TRANSPORT_HTTP,
    MCP_TRANSPORT_STDIO,
    OPENROUTER_BASE_URL,
    PROVIDER_CUSTOM,
    PROVIDER_LOCAL,
    PROVIDER_OPENROUTER,
    TRANSLUCENCY_AUTO,
    TRANSLUCENCY_OFF,
)
from agent_project.devices.models import Device
from agent_project.gui.devices_settings import DevicesSettingsPage
from agent_project.gui.form_helpers import (
    HintLabel,
    fit_list,
    style_card_list,
)
from agent_project.gui.glass import reduce_transparency
from agent_project.gui.glass_dialog import GlassDialog
from agent_project.gui.mcp_exposure import ExposedToolsBox
from agent_project.gui.motion import pop
from agent_project.gui.theme import TOKENS
from agent_project.mcp_catalog import find_record, parse_args, records
from agent_project.mcp_client import (
    add_mcp_server,
    probe_mcp_server,
    remove_mcp_server,
    update_mcp_server,
)
from agent_project.mcp_service import desk_client_urls, desk_service
from agent_project.settings import (
    AppSettings,
    add_mount,
    copy_settings,
    remove_mount,
    update_mount,
    validate_settings,
)

_LOCAL_HELP = (
    "Local calls an OpenAI-compatible server on this machine "
    "(Ollama, llama.cpp, or LM Studio). "
    f"The default address is {LOCAL_DEFAULT_BASE}. A key is optional."
)


class SettingsDialog(GlassDialog):
    def __init__(
        self,
        settings: AppSettings,
        parent=None,
        on_intensity: Callable[[int], None] | None = None,
        known_devices: list[Device] | None = None,
        glass_status: str = "",
    ) -> None:
        super().__init__(parent, settings.translucency, settings.glass_intensity)
        self._on_intensity = on_intensity
        self._glass_status = glass_status
        self.setWindowTitle(GUI_SETTINGS_TITLE)
        self.resize(GUI_SETTINGS_WIDTH, GUI_SETTINGS_HEIGHT)
        self._settings = copy_settings(settings)
        self._selected_mount = ""
        self._selected_mcp = ""
        tabs = self._tabs = QTabWidget()
        tabs.addTab(_scrolled(self._general_page()), "General")
        tabs.addTab(_scrolled(self._mcp_page()), "MCP servers")
        tabs.addTab(_scrolled(self._appearance_page()), GUI_APPEARANCE_TAB)
        self.devices_page = DevicesSettingsPage(self._settings, known_devices or [])
        tabs.addTab(_scrolled(self.devices_page), GUI_DEVICES_TAB)
        save = QPushButton("Save")
        close = QPushButton("Close")
        self._test = QPushButton("Test connection")
        self._test.clicked.connect(self._test_connection)
        save.clicked.connect(self._save)
        close.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addWidget(self._test)
        buttons.addStretch(1)
        buttons.addWidget(close)
        buttons.addWidget(save)
        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addLayout(buttons)
        _widen_inputs(self)
        self._show_provider(self._settings.provider)
        self._fill_mounts()
        self._refresh_desk_mcp()
        self._fill_mcp()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        pop(self)

    def saved_settings(self) -> AppSettings:
        return self._settings

    def _general_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(TOKENS.spacing.md)
        self._error = HintLabel()
        self._mcp_status = HintLabel()
        self._mcp_status.setObjectName("")
        self._mcp_urls = HintLabel()
        self._mcp_urls.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self._mcp_toggle = QPushButton()
        self._mcp_toggle.clicked.connect(self._toggle_desk_mcp)
        self._provider = QComboBox()
        self._provider.addItem("OpenRouter", PROVIDER_OPENROUTER)
        self._provider.addItem("Custom", PROVIDER_CUSTOM)
        self._provider.addItem("Local", PROVIDER_LOCAL)
        index = self._provider.findData(self._settings.provider)
        self._provider.setCurrentIndex(max(0, index))
        self._provider.setDisabled(self._settings.provider_locked)
        self._provider.currentIndexChanged.connect(self._provider_changed)
        self._or_fields = QWidget()
        self._custom_fields = QWidget()
        self._local_fields = QWidget()
        self._or_key = _secret(
            self._settings.openrouter_key, self._settings.openrouter_key_locked
        )
        self._or_model = _text(
            self._settings.openrouter_model, self._settings.openrouter_model_locked
        )
        or_form = QFormLayout(self._or_fields)
        or_form.addRow("API link (locked)", QLabel(OPENROUTER_BASE_URL))
        or_form.addRow("API key", self._or_key)
        or_form.addRow("Model", self._or_model)
        self._custom_base = _text(
            self._settings.custom_base, self._settings.custom_base_locked
        )
        self._custom_key = _secret(
            self._settings.custom_key, self._settings.custom_key_locked
        )
        self._custom_model = _text(
            self._settings.custom_model, self._settings.custom_model_locked
        )
        custom_form = QFormLayout(self._custom_fields)
        custom_form.addRow("API base URL", self._custom_base)
        custom_form.addRow("API key", self._custom_key)
        custom_form.addRow("Model", self._custom_model)
        self._local_base = _text(
            self._settings.local_base, self._settings.local_base_locked
        )
        self._local_key = _secret(
            self._settings.local_key, self._settings.local_key_locked
        )
        self._local_model = _text(
            self._settings.local_model, self._settings.local_model_locked
        )
        local_help = QLabel(_LOCAL_HELP)
        local_help.setObjectName("hint")
        local_help.setWordWrap(True)
        local_form = QFormLayout()
        local_form.addRow("API base URL", self._local_base)
        local_form.addRow("API key (optional)", self._local_key)
        local_form.addRow("Model", self._local_model)
        local_box = QVBoxLayout(self._local_fields)
        local_box.addWidget(local_help)
        local_box.addLayout(local_form)
        self._mount_list = QListWidget()
        style_card_list(self._mount_list)
        self._mount_list.itemClicked.connect(self._pick_mount)
        self._mount_virtual = QLineEdit()
        self._mount_host = QLineEdit()
        browse = QPushButton("Select folder")
        browse.clicked.connect(self._browse_host)
        host_row = QHBoxLayout()
        host_row.addWidget(self._mount_host, 1)
        host_row.addWidget(browse)
        add_btn = QPushButton("Add")
        update_btn = QPushButton("Update")
        remove_btn = QPushButton("Remove")
        add_btn.clicked.connect(self._add_mount)
        update_btn.clicked.connect(self._update_mount)
        remove_btn.clicked.connect(self._remove_mount)
        self._mount_update = update_btn
        self._mount_remove = remove_btn
        mount_buttons = QHBoxLayout()
        mount_buttons.addWidget(add_btn)
        mount_buttons.addWidget(update_btn)
        mount_buttons.addWidget(remove_btn)
        layout.addWidget(self._error)
        layout.addWidget(self._mcp_status)
        layout.addWidget(self._mcp_urls)
        layout.addWidget(self._mcp_toggle)
        layout.addWidget(QLabel("API"))
        layout.addWidget(self._provider)
        layout.addWidget(self._or_fields)
        layout.addWidget(self._custom_fields)
        layout.addWidget(self._local_fields)
        layout.addWidget(QLabel("Mounts"))
        layout.addWidget(
            QLabel("Rows from .env stay fixed. Others can be added or removed.")
        )
        layout.addWidget(self._mount_list)
        layout.addWidget(QLabel("Virtual path"))
        layout.addWidget(self._mount_virtual)
        layout.addWidget(QLabel("Host folder"))
        layout.addLayout(host_row)
        layout.addLayout(mount_buttons)
        layout.addStretch(1)
        return page

    def _appearance_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(TOKENS.spacing.md)
        self._translucency = QComboBox()
        self._translucency.addItem("Auto (glass when available)", TRANSLUCENCY_AUTO)
        self._translucency.addItem("Off (solid)", TRANSLUCENCY_OFF)
        self._translucency.setCurrentIndex(
            max(0, self._translucency.findData(self._settings.translucency))
        )
        scale = TOKENS.glass
        self._intensity = QSlider(Qt.Orientation.Horizontal)
        self._intensity.setRange(scale.minimum, scale.maximum)
        self._intensity.setValue(self._settings.glass_intensity)
        self._intensity_timer = QTimer(self)
        self._intensity_timer.setSingleShot(True)
        self._intensity_timer.setInterval(scale.debounce_ms)
        self._intensity_timer.timeout.connect(self._push_intensity)
        self._intensity.valueChanged.connect(
            lambda _value: self._intensity_timer.start()
        )
        self._reduce_motion = QCheckBox(GUI_REDUCE_MOTION_LABEL)
        self._reduce_motion.setChecked(self._settings.reduce_motion)
        note = HintLabel()
        if reduce_transparency():
            self._intensity.setEnabled(False)
            note.setText(GUI_REDUCE_TRANSPARENCY_NOTE)
        layout.addWidget(QLabel("Translucency (applies after restart)"))
        layout.addWidget(self._translucency)
        if self._glass_status:
            status = HintLabel()
            status.setText(self._glass_status)
            self.glass_status_label = status
            layout.addWidget(status)
        layout.addWidget(QLabel(GUI_GLASS_INTENSITY_LABEL))
        layout.addWidget(self._intensity)
        layout.addWidget(note)
        layout.addWidget(self._reduce_motion)
        layout.addStretch(1)
        return page

    def _push_intensity(self) -> None:
        if self._on_intensity is not None:
            self._on_intensity(self._intensity.value())

    def _mcp_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(TOKENS.spacing.md)
        self._mcp_error = HintLabel()
        self._mcp_result = HintLabel()
        help_label = self._mcp_help = HintLabel(
            "stdio launches a command on this machine. "
            "http calls one URL. Servers from MCP_SERVERS stay fixed."
        )
        self._mcp_list = QListWidget()
        style_card_list(self._mcp_list)
        self._mcp_list.itemClicked.connect(self._pick_mcp)
        self._mcp_name = QLineEdit()
        self._mcp_transport = QComboBox()
        self._mcp_transport.addItem("stdio", MCP_TRANSPORT_STDIO)
        self._mcp_transport.addItem("http", MCP_TRANSPORT_HTTP)
        self._mcp_command = QLineEdit()
        self._mcp_args = QLineEdit()
        self._mcp_args.setPlaceholderText('["-m", "agent_project.mcp_ping"]')
        self._mcp_cwd = QLineEdit()
        self._mcp_url = QLineEdit()
        self._mcp_url.setPlaceholderText("http://127.0.0.1:8765/mcp")
        form = QFormLayout()
        form.addRow("Name", self._mcp_name)
        form.addRow("Transport", self._mcp_transport)
        form.addRow("Command", self._mcp_command)
        form.addRow("Arguments", self._mcp_args)
        form.addRow("Working directory", self._mcp_cwd)
        form.addRow("URL", self._mcp_url)
        add_btn = QPushButton("Add")
        update_btn = QPushButton("Update")
        remove_btn = QPushButton("Remove")
        check_btn = QPushButton("Check")
        add_btn.clicked.connect(self._add_mcp)
        update_btn.clicked.connect(self._update_mcp)
        remove_btn.clicked.connect(self._remove_mcp)
        check_btn.clicked.connect(self._check_mcp)
        self._mcp_update = update_btn
        self._mcp_remove = remove_btn
        row = QHBoxLayout()
        row.addWidget(add_btn)
        row.addWidget(update_btn)
        row.addWidget(remove_btn)
        row.addWidget(check_btn)
        layout.addWidget(self._mcp_error)
        layout.addWidget(help_label)
        layout.addWidget(self._mcp_list)
        layout.addLayout(form)
        layout.addWidget(self._mcp_result)
        layout.addLayout(row)
        self.exposed_tools = ExposedToolsBox(self._settings.mcp_exposed_tools)
        layout.addWidget(self.exposed_tools)
        layout.addStretch(1)
        return page

    def _provider_changed(self) -> None:
        self._show_provider(str(self._provider.currentData()))

    def _show_provider(self, provider: str) -> None:
        self._or_fields.setVisible(provider == PROVIDER_OPENROUTER)
        self._custom_fields.setVisible(provider == PROVIDER_CUSTOM)
        self._local_fields.setVisible(provider == PROVIDER_LOCAL)

    def _fill_mounts(self) -> None:
        self._mount_list.clear()
        for item in self._settings.mounts:
            mark = " locked" if item.locked else ""
            row = QListWidgetItem(f"{item.virtual}{mark}")
            row.setData(Qt.ItemDataRole.UserRole, item.virtual)
            self._mount_list.addItem(row)
        fit_list(self._mount_list, GUI_NO_MOUNTS)

    def _pick_mount(self, item: QListWidgetItem) -> None:
        virtual = str(item.data(Qt.ItemDataRole.UserRole) or "")
        self._selected_mount = virtual
        entry = next(
            (row for row in self._settings.mounts if row.virtual == virtual),
            None,
        )
        if entry is None:
            return
        self._mount_virtual.setText(entry.virtual)
        self._mount_host.setText(entry.host)
        self._mount_virtual.setDisabled(entry.locked)
        self._mount_host.setDisabled(entry.locked)
        self._mount_update.setDisabled(entry.locked)
        self._mount_remove.setDisabled(entry.locked)

    def _browse_host(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Host folder")
        if folder:
            self._mount_host.setText(folder)

    def _add_mount(self) -> None:
        error = add_mount(
            self._settings, self._mount_virtual.text(), self._mount_host.text()
        )
        self._mount_feedback(error)

    def _update_mount(self) -> None:
        if not self._selected_mount:
            self._error.setText("Select a mount first.")
            return
        error = update_mount(
            self._settings,
            self._selected_mount,
            self._mount_virtual.text(),
            self._mount_host.text(),
        )
        if error is None:
            self._selected_mount = self._mount_virtual.text().strip()
        self._mount_feedback(error)

    def _remove_mount(self) -> None:
        if not self._selected_mount:
            self._error.setText("Select a mount first.")
            return
        error = remove_mount(self._settings, self._selected_mount)
        if error is None:
            self._selected_mount = ""
            self._mount_virtual.clear()
            self._mount_host.clear()
        self._mount_feedback(error)

    def _mount_feedback(self, error: str | None) -> None:
        self._error.setText(error or "")
        if error is None:
            self._fill_mounts()

    def _toggle_desk_mcp(self) -> None:
        service = desk_service()
        turning_on = not service.running()
        ok, message = service.start() if turning_on else service.stop()
        self._refresh_desk_mcp()
        if not ok:
            self._error.setText(message)

    def _refresh_desk_mcp(self) -> None:
        running = desk_service().running()
        self._mcp_status.setText(
            "Desk MCP is running." if running else "Desk MCP is off."
        )
        urls = "\n".join(desk_client_urls())
        self._mcp_urls.setText(
            f"{urls}\nstreamable HTTP on these addresses only, while the server is on."
        )
        self._mcp_toggle.setText("Turn MCP off" if running else "Turn MCP on")

    def _fill_mcp(self) -> None:
        self._mcp_list.clear()
        for item in records():
            mark = " locked" if item.locked else ""
            row = QListWidgetItem(f"{item.name} · {item.transport}{mark}")
            row.setData(Qt.ItemDataRole.UserRole, item.name)
            self._mcp_list.addItem(row)
        fit_list(self._mcp_list, GUI_NO_MCP_SERVERS)

    def _pick_mcp(self, item: QListWidgetItem) -> None:
        name = str(item.data(Qt.ItemDataRole.UserRole) or "")
        self._selected_mcp = name
        record = find_record(name)
        if record is None:
            return
        self._mcp_name.setText(record.name)
        index = self._mcp_transport.findData(record.transport)
        self._mcp_transport.setCurrentIndex(max(0, index))
        self._mcp_command.setText(record.command)
        self._mcp_args.setText(json.dumps(list(record.args)) if record.args else "")
        self._mcp_cwd.setText(record.cwd or "")
        self._mcp_url.setText(record.url)
        locked = record.locked
        for field in (
            self._mcp_name,
            self._mcp_command,
            self._mcp_args,
            self._mcp_cwd,
            self._mcp_url,
        ):
            field.setDisabled(locked)
        self._mcp_transport.setDisabled(locked)
        self._mcp_update.setDisabled(locked)
        self._mcp_remove.setDisabled(locked)

    def _typed_args(self) -> tuple[str, str | None]:
        parsed, error = parse_args(self._mcp_args.text())
        if error or parsed is None:
            return "", error or "Arguments must be a JSON list of strings."
        return json.dumps(list(parsed)), None

    def _add_mcp(self) -> None:
        args_json, error = self._typed_args()
        if error:
            self._mcp_error.setText(error)
            return
        result = add_mcp_server(
            self._mcp_name.text(),
            str(self._mcp_transport.currentData()),
            self._mcp_command.text(),
            args_json,
            self._mcp_cwd.text(),
            self._mcp_url.text(),
        )
        self._after_mcp(result.text)

    def _update_mcp(self) -> None:
        if not self._selected_mcp:
            self._mcp_error.setText("Select a server to update.")
            return
        args_json, error = self._typed_args()
        if error:
            self._mcp_error.setText(error)
            return
        result = update_mcp_server(
            self._selected_mcp,
            new_name=self._mcp_name.text(),
            transport=str(self._mcp_transport.currentData()),
            command=self._mcp_command.text(),
            args_json=args_json,
            cwd=self._mcp_cwd.text(),
            url=self._mcp_url.text(),
        )
        if _ok(result.text):
            self._selected_mcp = self._mcp_name.text().strip()
        self._after_mcp(result.text)

    def _remove_mcp(self) -> None:
        name = self._selected_mcp or self._mcp_name.text()
        result = remove_mcp_server(name)
        if _ok(result.text):
            self._selected_mcp = ""
        self._after_mcp(result.text)

    def _check_mcp(self) -> None:
        name = self._selected_mcp or self._mcp_name.text().strip()
        if not name:
            self._mcp_error.setText("Select a server to check.")
            return
        report = probe_mcp_server(name)
        tools = report.get("tools") or []
        names = ""
        if isinstance(tools, list):
            names = ", ".join(str(item) for item in tools)
        message = str(report.get("message") or "")
        if names:
            message = f"{message} Tools: {names}."
        self._mcp_error.setText("")
        self._mcp_result.setText(message)

    def _after_mcp(self, text: str) -> None:
        message = _error_message(text)
        self._mcp_error.setText(message or "")
        if message is None:
            self._fill_mcp()

    def _test_connection(self) -> None:
        self._read_fields()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            _ok, message, _models = check_connection(self._settings)
        finally:
            QApplication.restoreOverrideCursor()
        self._error.setText(message)

    def _save(self) -> None:
        self._read_fields()
        error = validate_settings(self._settings)
        if error:
            self._error.setText(error)
            return
        self.accept()

    def _read_fields(self) -> None:
        self._settings.translucency = str(self._translucency.currentData())
        self._settings.glass_intensity = self._intensity.value()
        self._settings.reduce_motion = self._reduce_motion.isChecked()
        self.devices_page.read_into(self._settings)
        self._settings.mcp_exposed_tools = self.exposed_tools.selected()
        if not self._settings.provider_locked:
            self._settings.provider = str(self._provider.currentData())
        self._settings.openrouter_key = _read_secret(
            self._or_key,
            self._settings.openrouter_key,
            self._settings.openrouter_key_locked,
        )
        self._settings.openrouter_model = _read_text(
            self._or_model,
            self._settings.openrouter_model,
            self._settings.openrouter_model_locked,
        )
        self._settings.custom_base = _read_text(
            self._custom_base,
            self._settings.custom_base,
            self._settings.custom_base_locked,
        )
        self._settings.custom_key = _read_secret(
            self._custom_key,
            self._settings.custom_key,
            self._settings.custom_key_locked,
        )
        self._settings.custom_model = _read_text(
            self._custom_model,
            self._settings.custom_model,
            self._settings.custom_model_locked,
        )
        self._settings.local_base = _read_text(
            self._local_base,
            self._settings.local_base,
            self._settings.local_base_locked,
        )
        self._settings.local_key = _read_secret(
            self._local_key,
            self._settings.local_key,
            self._settings.local_key_locked,
        )
        self._settings.local_model = _read_text(
            self._local_model,
            self._settings.local_model,
            self._settings.local_model_locked,
        )


def _scrolled(page: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(page)
    return area


def _widen_inputs(root: QWidget) -> None:
    """Fields fill the row so text is never clipped; popups fit their items."""
    for form in root.findChildren(QFormLayout):
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    for field in root.findChildren(QLineEdit):
        field.setMinimumWidth(GUI_INPUT_MIN_WIDTH)
        field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    for combo in root.findChildren(QComboBox):
        combo.setMinimumWidth(GUI_INPUT_MIN_WIDTH)
        combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        combo.view().setMinimumWidth(GUI_COMBO_POPUP_MIN_WIDTH)


def _secret(value: str, locked: bool) -> QLineEdit:
    field = QLineEdit()
    field.setEchoMode(QLineEdit.EchoMode.Password)
    if locked:
        field.setPlaceholderText(GUI_LOCKED_PLACEHOLDER)
        field.setDisabled(True)
        return field
    field.setText(value)
    return field


def _text(value: str, locked: bool) -> QLineEdit:
    field = QLineEdit(value)
    field.setDisabled(locked)
    if locked:
        field.setPlaceholderText(GUI_LOCKED_PLACEHOLDER)
    return field


def _read_text(field: QLineEdit, current: str, locked: bool) -> str:
    if locked:
        return current
    return field.text().strip()


def _read_secret(field: QLineEdit, current: str, locked: bool) -> str:
    return _read_text(field, current, locked)


def _ok(text: str) -> bool:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return False
    return isinstance(payload, dict) and payload.get("status") == "ok"


def _error_message(text: str) -> str | None:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return text
    if not isinstance(payload, dict) or payload.get("status") == "ok":
        return None
    message = payload.get("message")
    return str(message) if message else text
