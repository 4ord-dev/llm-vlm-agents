"""New-workspace wizard for the desktop app."""

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWizard,
    QWizardPage,
)

from agent_project.consts import TRANSLUCENCY_AUTO
from agent_project.gui.glass_dialog import GlassWizard
from agent_project.workspace import (
    WorkspaceSpec,
    create_workspace,
    slug_virtual,
    validate_name,
    validate_spec,
    validate_workspace_dir,
    workspace_file_path,
)

_REAL = 0
_VIRTUAL = 1


class NamePage(QWizardPage):
    def __init__(self) -> None:
        super().__init__()
        self.setTitle("New workspace")
        self.name = QLineEdit()
        self.path = QLineEdit()
        self.name.textChanged.connect(self._mark_complete)
        self.path.textChanged.connect(self._check_path)
        self.status = QLabel()
        self.status.setObjectName("hint")
        self.use_global = QCheckBox("Use global management scope")
        pick = QPushButton("Select")
        pick.clicked.connect(self._pick)
        row = QHBoxLayout()
        row.addWidget(self.path)
        row.addWidget(pick)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Name"))
        layout.addWidget(self.name)
        layout.addWidget(QLabel("Folder"))
        layout.addLayout(row)
        layout.addWidget(self.status)
        layout.addWidget(self.use_global)
        self.registerField("ws_name*", self.name)
        self.registerField("ws_path*", self.path)

    def isComplete(self) -> bool:
        return (
            validate_name(self.name.text()) is None
            and validate_workspace_dir(self.path.text()) is None
        )

    def _pick(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Workspace folder")
        if folder:
            self.path.setText(folder)

    def _check_path(self, text: str) -> None:
        error = validate_workspace_dir(text) if text.strip() else "Choose a folder."
        self.status.setText(error or "Folder exists.")
        self._mark_complete()

    def _mark_complete(self, _text: str = "") -> None:
        del _text
        self.completeChanged.emit()


class MountsPage(QWizardPage):
    def __init__(self) -> None:
        super().__init__()
        self.setTitle("Mounts")
        self.use_mounts = QCheckBox("Use mounting points")
        self.use_mounts.toggled.connect(self._toggle)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Real path", "Virtual path"])
        self.table.horizontalHeader().setStretchLastSection(True)
        add = QPushButton("Add")
        remove = QPushButton("Remove")
        add.clicked.connect(self._add)
        remove.clicked.connect(self._remove)
        buttons = QHBoxLayout()
        buttons.addWidget(add)
        buttons.addWidget(remove)
        self.status = QLabel()
        self.status.setObjectName("hint")
        layout = QVBoxLayout(self)
        layout.addWidget(self.use_mounts)
        layout.addWidget(self.table)
        layout.addLayout(buttons)
        layout.addWidget(self.status)
        self._add_btn = add
        self._remove_btn = remove
        self._toggle(False)

    def isComplete(self) -> bool:
        if not self.use_mounts.isChecked():
            return True
        return bool(self.mounts())

    def _toggle(self, on: bool) -> None:
        self.table.setEnabled(on)
        self._add_btn.setEnabled(on)
        self._remove_btn.setEnabled(on)
        self.completeChanged.emit()

    def _add(self) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, _REAL, QTableWidgetItem(""))
        self.table.setItem(row, _VIRTUAL, QTableWidgetItem(""))
        self.table.setCurrentCell(row, _REAL)
        self.table.editItem(self.table.item(row, _REAL))

    def _remove(self) -> None:
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)

    def mounts(self) -> list[tuple[str, str]]:
        rows: list[tuple[str, str]] = []
        for index in range(self.table.rowCount()):
            host_item = self.table.item(index, _REAL)
            virt_item = self.table.item(index, _VIRTUAL)
            host = host_item.text().strip() if host_item else ""
            virtual = virt_item.text().strip() if virt_item else ""
            if host:
                rows.append((host, virtual or slug_virtual("workspace")))
        return rows


class WorkspaceWizard(GlassWizard):
    def __init__(self, parent=None, translucency: str = TRANSLUCENCY_AUTO) -> None:
        super().__init__(parent, translucency)
        self.setWindowTitle("New workspace")
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)
        self._name = NamePage()
        self._mounts = MountsPage()
        self.addPage(self._name)
        self.addPage(self._mounts)
        self.setButtonText(QWizard.WizardButton.CancelButton, "Cancel")
        self.setButtonText(QWizard.WizardButton.BackButton, "Back")
        self.setButtonText(QWizard.WizardButton.FinishButton, "Finish")
        self.setOption(QWizard.WizardOption.NoCancelButtonOnLastPage, False)
        self.created_path: Path | None = None

    def accept(self) -> None:
        path = self.workspace_file()
        if path is None:
            return
        self.created_path = path
        super().accept()

    def workspace_file(self) -> Path | None:
        spec = WorkspaceSpec(
            name=self._name.name.text().strip(),
            workspace_dir=Path(self._name.path.text().strip()),
            use_global_management=self._name.use_global.isChecked(),
            use_mounting_points=self._mounts.use_mounts.isChecked(),
            mounts=self._mounts.mounts(),
        )
        error = validate_spec(spec)
        if error:
            self._mounts.status.setText(error)
            return None
        create_workspace(spec)
        return workspace_file_path(spec.workspace_dir, spec.name)
