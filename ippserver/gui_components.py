"""Shared Qt widgets used by the standalone desktop launchers."""

from PySide6 import QtWidgets


class PathPicker(QtWidgets.QWidget):
    def __init__(self, path="", *, directory=False, file_filter="All files (*)", parent=None):
        super().__init__(parent)
        self.directory = directory
        self.file_filter = file_filter
        self.edit = QtWidgets.QLineEdit(path)
        self.button = QtWidgets.QPushButton("选择")
        self.button.clicked.connect(self.choose)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.edit)
        layout.addWidget(self.button)

    def text(self):
        return self.edit.text().strip()

    def setText(self, value):
        self.edit.setText(value)

    def choose(self):
        if self.directory:
            path = QtWidgets.QFileDialog.getExistingDirectory(self, "选择目录", self.text())
        else:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(
                self, "选择文件", self.text(), self.file_filter
            )
        if path:
            self.setText(path)
