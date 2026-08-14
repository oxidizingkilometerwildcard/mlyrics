"""Popup log window.

Shows the app's log messages in a closable dialog, opened from the hamburger
menu. New messages appended while the dialog is open appear live; the Clear
button empties the buffer (and the main window's stored copy).
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

MAX_LOG_LINES = 5000


class LogDialog(QDialog):
    cleared = Signal()

    def __init__(self, lines: list[str], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Log")
        self.setMinimumSize(560, 360)

        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setMaximumBlockCount(MAX_LOG_LINES)
        self.view.setFont(QFont("Monospace", 9))

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setAutoDefault(False)
        self.clear_btn.clicked.connect(self._clear)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)

        button_row = QHBoxLayout()
        button_row.addStretch(1)
        button_row.addWidget(self.clear_btn)
        button_row.addWidget(buttons)

        layout = QVBoxLayout(self)
        layout.addWidget(self.view)
        layout.addLayout(button_row)

        self.rebuild(lines)

    def rebuild(self, lines: list[str]) -> None:
        self.view.setPlainText("\n".join(lines))
        self._scroll_to_bottom()

    def append_line(self, message: str) -> None:
        self.view.appendPlainText(message)
        self._scroll_to_bottom()

    def _scroll_to_bottom(self) -> None:
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _clear(self) -> None:
        self.view.clear()
        self.cleared.emit()
