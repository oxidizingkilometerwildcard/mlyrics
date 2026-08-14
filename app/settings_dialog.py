"""Settings dialog for mlyrics."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from .sources.base import proxy_url


class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Settings")
        self.setMinimumWidth(460)

        genius_box = QGroupBox("Genius")
        genius_layout = QFormLayout(genius_box)
        self.client_id_edit = QLineEdit(settings.get("genius/client_id", ""))
        self.client_id_edit.setPlaceholderText("Client ID")
        self.client_secret_edit = QLineEdit(settings.get("genius/client_secret", ""))
        self.client_secret_edit.setPlaceholderText("Client Secret")
        self.client_secret_edit.setEchoMode(QLineEdit.Password)
        genius_layout.addRow("Client ID:", self.client_id_edit)
        genius_layout.addRow("Client Secret:", self.client_secret_edit)
        test_button = QPushButton("Test connection")
        test_button.clicked.connect(self._test_genius)
        hint = QLabel(
            "Optional but recommended. Create a free API client at "
            "genius.com/api-clients and paste its Client ID and Secret. "
            "The app obtains a read-only access token automatically. "
            "LRCLIB works without any credentials."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray;")
        genius_layout.addRow(test_button)
        genius_layout.addRow(hint)

        behavior_box = QGroupBox("Behavior")
        behavior = QVBoxLayout(behavior_box)
        self.overwrite_check = QCheckBox("Don't overwrite lyrics that already exist")
        self.overwrite_check.setChecked(not bool(settings.get("overwrite", False)))
        self.strip_check = QCheckBox("Strip parenthesized lines (e.g. (Instrumental))")
        self.strip_check.setChecked(bool(settings.get("strip_parenthesized", False)))
        behavior.addWidget(self.overwrite_check)
        behavior.addWidget(self.strip_check)

        sources_box = QGroupBox("Lyrics sources")
        sources_layout = QVBoxLayout(sources_box)
        hint = QLabel(
            "Checked sources are queried in order, top to bottom. "
            "DarkLyrics is scraped from darklyrics.com (~1 request/second); "
            "it has no API and no credentials."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray;")
        sources_layout.addWidget(hint)

        sources_row = QHBoxLayout()
        enabled = list(settings.get("sources/enabled", []))
        self.source_list = QListWidget()
        self.source_list.setMaximumHeight(150)
        for name in settings.sources_list():
            item = QListWidgetItem(name)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if name in enabled else Qt.Unchecked)
            self.source_list.addItem(item)
        sources_row.addWidget(self.source_list, 1)

        order_buttons = QVBoxLayout()
        move_up = QPushButton("Move up")
        move_down = QPushButton("Move down")
        move_up.clicked.connect(lambda: self._move_source(-1))
        move_down.clicked.connect(lambda: self._move_source(1))
        order_buttons.addWidget(move_up)
        order_buttons.addWidget(move_down)
        order_buttons.addStretch(1)
        sources_row.addLayout(order_buttons)
        sources_layout.addLayout(sources_row)

        proxy_box = QGroupBox("Proxy")
        proxy_layout = QFormLayout(proxy_box)
        self.proxy_enabled = QCheckBox("Enable proxy")
        self.proxy_enabled.setChecked(bool(settings.get("proxy/enabled", False)))
        self.proxy_type = QComboBox()
        self.proxy_type.addItems(["http", "socks5"])
        self.proxy_type.setCurrentText(settings.get("proxy/type", "http"))
        self.proxy_host = QLineEdit(settings.get("proxy/host", ""))
        self.proxy_host.setPlaceholderText("127.0.0.1")
        self.proxy_port = QSpinBox()
        self.proxy_port.setRange(0, 65535)
        self.proxy_port.setValue(int(settings.get("proxy/port", 0) or 0))
        proxy_layout.addRow(self.proxy_enabled)
        proxy_layout.addRow("Type:", self.proxy_type)
        proxy_layout.addRow("Host:", self.proxy_host)
        proxy_layout.addRow("Port:", self.proxy_port)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(genius_box)
        layout.addWidget(behavior_box)
        layout.addWidget(sources_box)
        layout.addWidget(proxy_box)
        layout.addWidget(buttons)

    def _proxy_values(self) -> dict:
        return {
            "enabled": self.proxy_enabled.isChecked(),
            "type": self.proxy_type.currentText(),
            "host": self.proxy_host.text().strip(),
            "port": self.proxy_port.value(),
        }

    def _move_source(self, delta: int) -> None:
        row = self.source_list.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self.source_list.count():
            return
        item = self.source_list.takeItem(row)
        self.source_list.insertItem(target, item)
        self.source_list.setCurrentRow(target)

    def _test_genius(self) -> None:
        from .sources.genius import GeniusSource

        source = GeniusSource(
            client_id=self.client_id_edit.text().strip(),
            client_secret=self.client_secret_edit.text().strip(),
            proxy=self._proxy_values(),
        )
        ok, message = source.check_auth()
        if ok:
            QMessageBox.information(self, "Genius", message)
        else:
            QMessageBox.warning(self, "Genius", message)

    def _accept(self) -> None:
        proxy = self._proxy_values()
        if proxy["enabled"] and proxy_url(proxy) is None:
            QMessageBox.warning(
                self,
                "Invalid proxy",
                "Proxy is enabled, but the host or port is missing or invalid. "
                "Enter a host and a port between 1 and 65535, or disable the proxy.",
            )
            return
        s = self.settings
        s.set("genius/client_id", self.client_id_edit.text().strip())
        s.set("genius/client_secret", self.client_secret_edit.text().strip())
        s.set("overwrite", not self.overwrite_check.isChecked())
        s.set("strip_parenthesized", self.strip_check.isChecked())
        s.set("proxy/enabled", proxy["enabled"])
        s.set("proxy/type", proxy["type"])
        s.set("proxy/host", proxy["host"])
        s.set("proxy/port", proxy["port"])
        order = []
        enabled = []
        for i in range(self.source_list.count()):
            item = self.source_list.item(i)
            order.append(item.text())
            if item.checkState() == Qt.Checked:
                enabled.append(item.text())
        s.set("sources/order", order)
        s.set("sources/enabled", enabled)
        s.sync()
        self.accept()
