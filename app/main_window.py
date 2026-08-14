"""Main application window."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import (
    QEvent,
    QItemSelection,
    QItemSelectionModel,
    QRect,
    QThreadPool,
    Qt,
)
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QSizePolicy,
    QSplitter,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import tagger
from . import colorscheme
from .help_dialog import HelpDialog
from .keybindings import KEY_COMMANDS, VIM_BINDINGS, VIM_COMMANDS
from .log_dialog import LogDialog
from .lyrics_panel import LyricsPanel
from .settings import Settings
from .settings_dialog import SettingsDialog
from .sources import build_sources, proxy_from_settings
from .sources.base import proxy_url
from .track_model import Track, TrackStatus
from .worker import ScanTask, SearchTask, TaskSignals

NEGATIVE_TEXT = QColor("#da4453")


def _hint_color(colors: colorscheme.SchemeColors) -> QColor:
    """Muted text color for placeholder hints (text blended 55% toward window)."""
    t, w = colors.text, colors.window
    return QColor(
        int(t.red() * 0.55 + w.red() * 0.45),
        int(t.green() * 0.55 + w.green() * 0.45),
        int(t.blue() * 0.55 + w.blue() * 0.45),
    )


class _TrackTable(QTableWidget):
    """QTableWidget that paints the whole hovered row above the view content.

    Painted in ``paintEvent`` after ``QTableWidget`` has drawn every cell so
    the highlight lands on top of alternating-row backgrounds exactly once.
    """

    hovered_row = -1

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        row = self.hovered_row
        if row < 0:
            return
        visual = self.visualRow(row)
        if visual < 0:
            return
        y = self.rowViewportPosition(visual)
        if y < 0:
            return
        if self.selectionModel().isRowSelected(row):
            return
        viewport = self.viewport()
        hover = QColor(self.palette().color(QPalette.ColorRole.Highlight))
        hover.setAlpha(40)
        painter = QPainter(viewport)
        painter.fillRect(0, y, viewport.width(), self.rowHeight(visual), hover)
        painter.end()


class _RowHighlightDelegate(QStyledItemDelegate):
    """Suppress the per-cell focus/hover box; whole-row highlight is painted
    by ``_TrackTable``."""

    def paint(self, painter, option, index) -> None:
        opt = QStyleOptionViewItem(option)
        opt.state &= ~(
            QStyle.StateFlag.State_HasFocus | QStyle.StateFlag.State_MouseOver
        )
        super().paint(painter, opt, index)

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        if index.column() == COL_STATUS:
            option.displayAlignment = Qt.AlignmentFlag.AlignCenter
        if index.column() == COL_INDEX:
            option.displayAlignment = Qt.AlignmentFlag.AlignCenter

COLORS = {
    TrackStatus.HAS: QColor("#2e7d32"),
    TrackStatus.MISSING: QColor("#757575"),
    TrackStatus.FOUND: QColor("#1565c0"),
    TrackStatus.NOT_FOUND: QColor("#c62828"),
    TrackStatus.ERROR: QColor("#c62828"),
    TrackStatus.SAVED: QColor("#2e7d32"),
}

STATUS_TEXT = {
    TrackStatus.HAS: "\u2713 EMBEDDED",
    TrackStatus.MISSING: "\u2022 MISSING",
    TrackStatus.FOUND: "\u2605 CACHED",
    TrackStatus.NOT_FOUND: "\u2717 NOT FOUND",
    TrackStatus.ERROR: "\u26a0 ERROR",
    TrackStatus.SAVED: "\u2713 SAVED",
}

HEADERS = ["#", "Title", "Artist", "Album", "Track No.", "Source", "Status"]

COL_INDEX = 0       # order added
COL_TITLE = 1
COL_ARTIST = 2
COL_ALBUM = 3
COL_TRACK_NO = 4
COL_SOURCE = 5
COL_STATUS = 6
KEY_COL = COL_STATUS  # the track key is stored on this item via Qt.UserRole

MAX_UNDO = 50

_DEFAULT_TABLE_QSS = (
    "QTableWidget { background: palette(base);"
    " border: 1px solid palette(alternate-base); border-radius: 4px; }"
    "QTableWidget::item:hover { background: transparent; border-radius: 0px; }"
    "QTableWidget::item:alternate { background: palette(alternate-base); }"
    "QHeaderView::section { background: palette(button); color: palette(text);"
    " font-weight: normal; border: none;"
    " border-right: 1px solid palette(alternate-base);"
    " border-bottom: 1px solid palette(alternate-base); padding: 4px 8px; }"
    "QHeaderView::section:last { border-right: none; }"
)

_DEFAULT_TEXT_QSS = (
    "%s { background: palette(base);"
    " border: 1px solid palette(alternate-base); border-radius: 4px; }"
)


class MainWindow(QMainWindow):
    def __init__(self, theme: colorscheme.SchemeColors | None = None):
        super().__init__()
        self.theme = theme
        self.setWindowTitle("mlyrics \u2014 lyrics finder")
        self.resize(980, 640)

        self.settings = Settings()
        self.signals = TaskSignals()
        self.pool = QThreadPool.globalInstance()
        self.pool.setMaxThreadCount(6)

        self.tracks: dict[str, Track] = {}   # lowercase path -> Track
        self.rows: dict[str, int] = {}       # lowercase path -> table row
        self._added: list[str] = []          # lowercase path in order added
        self._build_sources()
        self._pending = 0
        self._undo_stack: list[tuple[str, object]] = []
        self._vim_mode = "normal"
        self._visual_anchor = 0
        self._hovered_row = -1

        self._build_ui()
        self._connect()
        self._update_counts()
        if self.theme is not None:
            self._apply_bottom_bar_theme(self.theme)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    # ------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        # --- actions ----------------------------------------------------
        self.add_folder_act = QAction("Add Folder\u2026", self)
        self.add_files_act = QAction("Add Files\u2026", self)
        self.tbar_save_act = QAction("Save", self)
        self.save_all_act = QAction("Save All", self)
        self.settings_act = QAction("Settings\u2026", self)
        self.remove_act = QAction("Remove Selected", self)
        self.clear_selected_act = QAction("Clear Lyrics from Selected", self)
        self.select_all_act = QAction("Select All", self)
        self.clear_all_act = QAction("Clear Lyrics from All", self)
        self.find_all_act = QAction("Find Lyrics for All", self)
        self.remove_all_act = QAction("Remove All", self)
        self.logs_act = QAction("Logs", self)
        self.help_act = QAction("Help", self)

        self.add_folder_act.setToolTip("Open a music folder  (o)")
        self.add_files_act.setToolTip("Add music files  (a)")
        self.tbar_save_act.setToolTip("Save all found lyrics  (Shift+S)")
        self.save_all_act.setToolTip("Save all found lyrics  (Shift+S)")
        self.find_all_act.setToolTip("Find lyrics for all tracks  (f)")
        self.remove_all_act.setToolTip("Remove all files from the list")
        self.logs_act.setToolTip("Open the log window")
        self.remove_act.setToolTip("Remove selected files from the list  (d)")
        self.clear_selected_act.setToolTip("Remove embedded lyrics from selected files  (x)")
        self.settings_act.setToolTip("Settings")
        self.help_act.setToolTip("Keyboard shortcuts and help  (F1)")

        self.add_folder_act.setShortcut("Ctrl+O")
        self.add_files_act.setShortcut("Ctrl+N")
        self.tbar_save_act.setShortcut("Ctrl+S")
        self.find_all_act.setShortcut("Ctrl+F")
        self.settings_act.setShortcut("Ctrl+Shift+,")
        self.remove_act.setShortcut("Delete")
        self.clear_selected_act.setShortcut("Ctrl+X")
        self.select_all_act.setShortcut("Ctrl+A")
        self.help_act.setShortcut("F1")

        self.add_folder_act.triggered.connect(self.add_folder)
        self.add_files_act.triggered.connect(self.add_files)
        self.tbar_save_act.triggered.connect(self.save_all)
        self.save_all_act.triggered.connect(self.save_all)
        self.find_all_act.triggered.connect(self.find_lyrics_all)
        self.remove_all_act.triggered.connect(self.remove_all)
        self.logs_act.triggered.connect(self.open_log)
        self.settings_act.triggered.connect(self.open_settings)
        self.remove_act.triggered.connect(self.remove_selected)
        self.clear_selected_act.triggered.connect(self.clear_selected)
        self.select_all_act.triggered.connect(self.select_all)
        self.clear_all_act.triggered.connect(self.clear_all)
        self.help_act.triggered.connect(self.open_help)

        # --- hamburger menu --------------------------------------------
        self.main_menu = QMenu(self)
        self.main_menu.addAction(self.add_folder_act)
        self.main_menu.addAction(self.add_files_act)
        self.main_menu.addAction(self.find_all_act)
        self.main_menu.addAction(self.save_all_act)
        self.main_menu.addSeparator()
        self.main_menu.addAction(self.remove_all_act)
        self.main_menu.addSeparator()
        self.main_menu.addAction(self.logs_act)
        self.main_menu.addAction(self.settings_act)
        self.main_menu.addAction(self.help_act)

        self.menu_btn = QToolButton()
        self.menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menu_btn.setMenu(self.main_menu)
        self.menu_btn.setToolTip("Menu")

        self._apply_icons()

        # --- toolbar (no menu bar) -------------------------------------
        toolbar = QToolBar("Main")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        toolbar.addAction(self.add_folder_act)
        toolbar.addAction(self.add_files_act)
        toolbar.addSeparator()
        toolbar.addAction(self.tbar_save_act)
        toolbar.addAction(self.remove_act)
        toolbar.addAction(self.clear_selected_act)
        spacer = QWidget()
        spacer.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        toolbar.addWidget(spacer)
        toolbar.addWidget(self.menu_btn)
        self.addToolBar(toolbar)

        # --- table ------------------------------------------------------
        self.table = _TrackTable(0, len(HEADERS))
        self.table.setItemDelegate(_RowHighlightDelegate(self.table))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSortingEnabled(True)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.sortItems(COL_INDEX, Qt.AscendingOrder)
        self.table.horizontalHeader().sortIndicatorChanged.connect(
            self._rebuild_row_map
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setStyleSheet(
            colorscheme.table_stylesheet(self.theme)
            if self.theme
            else _DEFAULT_TABLE_QSS
        )
        if self.theme is not None:
            self.table.setPalette(colorscheme.widget_palette(self.theme))
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.doubleClicked.connect(self._on_row_activated)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        self.table.setMouseTracking(True)
        self.table.viewport().setMouseTracking(True)
        self.table.entered.connect(self._on_table_entered)
        self.table.viewport().installEventFilter(self)

        # --- panel ------------------------------------------------------
        self.panel = LyricsPanel(theme=self.theme)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self.table)
        splitter.addWidget(self.panel)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([640, 340])
        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(8, 8, 8, 8)
        central_layout.addWidget(splitter, 1)

        # --- bottom bar (KDE settings-style footer) ---------------------
        self.bottom_bar = QWidget()
        self.bottom_bar.setObjectName("bottomBar")
        self.bottom_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.bottom_bar.setStyleSheet(
            "QWidget#bottomBar { background: palette(window);"
            " border-top: 1px solid palette(mid); }"
            "QLabel#emptyHint { color: palette(mid); }"
        )
        bottom_layout = QHBoxLayout(self.bottom_bar)
        bottom_layout.setContentsMargins(12, 6, 12, 4)
        bottom_layout.setSpacing(8)
        self.empty_hint = QLabel("Add a folder to get started.")
        self.empty_hint.setObjectName("emptyHint")
        bottom_layout.addWidget(self.empty_hint)
        bottom_layout.addStretch(1)
        bottom_layout.addWidget(self.panel.edit_btn)
        bottom_layout.addWidget(self.panel.revert_btn)
        bottom_layout.addWidget(self.panel.save_btn)
        central_layout.addWidget(self.bottom_bar)
        self.setCentralWidget(central)

        self.status_label = QLabel("")
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        bar = self.statusBar()
        bar.setContentsMargins(6, 2, 8, 4)
        bar.addWidget(self.status_label, 1)
        bar.addPermanentWidget(self.progress)

        # --- log buffer --------------------------------------------------
        self.log_dialog: LogDialog | None = None
        self._log_lines: list[str] = []

        self.setAcceptDrops(True)

    def _apply_theme(self, colors: colorscheme.SchemeColors) -> None:
        """(Re)apply the active scheme's colors to the panes and headers.

        Called when the KDE platform theme pushes a new palette (live scheme
        switch); no-op when the colors did not actually change.
        """
        if colors == self.theme:
            return
        self.theme = colors
        self.table.setStyleSheet(colorscheme.table_stylesheet(colors))
        self.table.setPalette(colorscheme.widget_palette(colors))
        self._apply_bottom_bar_theme(colors)
        self.panel.apply_theme(colors)
        self._apply_log_theme()

    def _apply_bottom_bar_theme(self, colors: colorscheme.SchemeColors) -> None:
        """Theme the footer so its buttons and hint follow the colorscheme."""
        q = colors.qss()
        self.bottom_bar.setStyleSheet(
            f"QWidget#bottomBar {{ background: {q['window']};"
            f" border-top: 1px solid {q['border']}; }}"
            f"QLabel#emptyHint {{ color: {_hint_color(colors).name()}; }}"
        )
        pal = colorscheme.widget_palette(colors)
        self.bottom_bar.setPalette(pal)
        for button in (
            self.panel.edit_btn,
            self.panel.revert_btn,
            self.panel.save_btn,
        ):
            button.setPalette(pal)

    def _apply_log_theme(self) -> None:
        """(Re)apply the active scheme's colors to the open log window."""
        if self.log_dialog is None or not self.log_dialog.isVisible():
            return
        view = self.log_dialog.view
        if self.theme is None:
            view.setStyleSheet(_DEFAULT_TEXT_QSS % "QPlainTextEdit")
            view.setPalette(QApplication.palette())
        else:
            view.setStyleSheet(
                colorscheme.text_stylesheet(self.theme, "QPlainTextEdit")
            )
            view.setPalette(colorscheme.widget_palette(self.theme))

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ApplicationPaletteChange:
            self._apply_theme(colorscheme.from_palette(QApplication.palette()))
        return super().event(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.theme is not None:
            self._apply_bottom_bar_theme(self.theme)
        self._align_panel_title()

    def _align_panel_title(self) -> None:
        """Give the track-name label the same height as a table column header.

        The lyrics panel and the table share their top edge; matching the
        title row's height to the header keeps both panes' content aligned.
        """
        header_height = self.table.horizontalHeader().height()
        if header_height > 0:
            self.panel.title_label.setMinimumHeight(header_height)

    def _theme_icon(self, names: list[str], standard=None) -> QIcon:
        for name in names:
            icon = QIcon.fromTheme(name)
            if not icon.isNull():
                return icon
        if standard is not None:
            return self.style().standardIcon(standard)
        return QIcon()

    def _make_clear_icon(self, color: QColor) -> QIcon:
        icon = QIcon()
        for size in (16, 22, 24, 32, 48):
            pm = QPixmap(size, size)
            pm.fill(Qt.transparent)
            painter = QPainter(pm)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(color, max(1, round(size / 6)))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            pad = size * 0.24
            painter.drawLine(pad, pad, size - pad, size - pad)
            painter.drawLine(size - pad, pad, pad, size - pad)
            painter.end()
            icon.addPixmap(pm)
        return icon

    def _apply_icons(self) -> None:
        mapping = [
            (self.add_folder_act, ["folder-open", "document-open-folder"], QStyle.SP_DirOpenIcon),
            (self.add_files_act, ["document-open", "media-playlist-append"], QStyle.SP_FileDialogContentsView),
            (self.tbar_save_act, ["document-save", "document-save-all"], QStyle.SP_DialogSaveButton),
            (self.save_all_act, ["document-save-all", "document-save"], QStyle.SP_DialogSaveButton),
            (self.find_all_act, ["edit-find", "system-search"], None),
            (self.remove_all_act, ["edit-delete", "list-remove"], None),
            (self.logs_act, ["text-x-generic", "document-text", "view-list-details"], QStyle.SP_FileDialogDetailedView),
            (self.settings_act, ["settings-configure", "configure"], None),
            (self.help_act, ["help-contents", "help-faq", "dialog-information"], QStyle.SP_MessageBoxInformation),
        ]
        for action, names, standard in mapping:
            action.setIcon(self._theme_icon(names, standard))
        self.clear_selected_act.setIcon(
            self._theme_icon(
                ["delete-comment", "edit-delete", "user-trash-full"],
                None,
            )
        )
        if self.clear_selected_act.icon().isNull():
            self.clear_selected_act.setIcon(self._make_clear_icon(NEGATIVE_TEXT))
        remove_icon = self._theme_icon(["list-remove", "edit-delete"], None)
        if remove_icon.isNull():
            remove_icon = self._make_clear_icon(NEGATIVE_TEXT)
        self.remove_act.setIcon(remove_icon)
        if self.remove_all_act.icon().isNull():
            self.remove_all_act.setIcon(remove_icon)
        menu_icon = self._theme_icon(
            ["open-menu", "view-more", "application-menu"],
            QStyle.SP_TitleBarMenuButton,
        )
        if menu_icon.isNull():
            menu_icon = self._make_clear_icon(
                self.palette().color(QPalette.ColorRole.Text)
            )
        self.menu_btn.setIcon(menu_icon)

    def _build_sources(self) -> None:
        self.sources = build_sources(self.settings)
        proxy = proxy_from_settings(self.settings)
        if proxy["enabled"] and proxy_url(proxy) is None:
            self.signals.log.emit(
                "Proxy is enabled but malformed (missing host or port); ignoring it."
            )

    def _connect(self) -> None:
        self.signals.track_loaded.connect(self._on_track_loaded)
        self.signals.scan_finished.connect(self._on_scan_finished)
        self.signals.search_done.connect(self._on_search_done)
        self.signals.search_failed.connect(self._on_search_failed)
        self.signals.log.connect(self._append_log)
        self.panel.save_requested.connect(self._save_current)

    def _append_log(self, message: str) -> None:
        self._log_lines.append(message)
        if len(self._log_lines) > 5000:
            del self._log_lines[: len(self._log_lines) - 5000]
        if self.log_dialog is not None and self.log_dialog.isVisible():
            self.log_dialog.append_line(message)

    def open_log(self) -> None:
        if self.log_dialog is not None and self.log_dialog.isVisible():
            self.log_dialog.raise_()
            self.log_dialog.activateWindow()
            return
        if self.log_dialog is None:
            self.log_dialog = LogDialog(self._log_lines, self)
            self.log_dialog.cleared.connect(self._clear_log_buffer)
        self.log_dialog.rebuild(self._log_lines)
        self.log_dialog.show()
        self._apply_log_theme()

    def _clear_log_buffer(self) -> None:
        self._log_lines.clear()

    # ---------------------------------------------------------- inputs
    def add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose a music folder")
        if folder:
            self._remember_last_folder(folder)
            self._start_scan([folder])

    def add_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Choose music files",
            self.settings.get("last_folder", ""),
            "Audio files (*.mp3 *.m4a *.aac *.flac *.ogg *.oga *.opus *.wma *.ape)",
        )
        if files:
            self._start_scan(files)

    def _remember_last_folder(self, folder: str) -> None:
        self.settings.set("last_folder", folder)
        self.settings.sync()

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        paths = []
        for url in event.mimeData().urls():
            local = url.toLocalFile()
            if local:
                paths.append(local)
        if paths:
            self._start_scan(paths)

    # ----------------------------------------------------------- scanning
    def _start_scan(self, paths: list[str]) -> None:
        self.progress.setVisible(True)
        self.signals.log.emit(f"Adding {len(paths)} path(s) from UI")
        self.pool.start(ScanTask(self.signals, paths))

    def _on_track_loaded(self, track: Track) -> None:
        key = str(track.path).lower()
        if key in self.tracks:
            return
        self.tracks[key] = track
        self._added.append(key)
        sorting = self.table.isSortingEnabled()
        if sorting:
            self.table.setSortingEnabled(False)
        row = self.table.rowCount()
        self.table.insertRow(row)
        items = [
            len(self._added),
            track.title,
            track.artist,
            track.album,
            track.track_number,
            track.source or "",
            (track.status, track.error),
        ]
        for col, value in enumerate(items):
            if isinstance(value, tuple):
                status, error = value
                text = STATUS_TEXT[status]
                color = COLORS[status]
            elif isinstance(value, int) and value > 0:
                text = str(value)
                color = None
            else:
                text = value or ""
                color = None
            item = QTableWidgetItem()
            if isinstance(value, int) and value > 0:
                item.setData(Qt.DisplayRole, value)
            else:
                item.setText(text)
            if color is not None:
                item.setForeground(color)
            if col == KEY_COL:
                item.setData(Qt.UserRole, key)
                if error:
                    item.setToolTip(error)
            self.table.setItem(row, col, item)
        if sorting:
            self.table.setSortingEnabled(True)
        self._rebuild_row_map()
        self._update_counts()

    def _on_scan_finished(self, added: int, skipped: int) -> None:
        self.progress.setVisible(False)
        self._update_counts(f"Scanned: {added} added, {skipped} duplicates skipped.")

    # ------------------------------------------------------------ editing
    def select_all(self) -> None:
        self.table.selectAll()

    def clear_all(self) -> None:
        self._clear_lyrics_from(list(self.tracks.values()))

    def remove_selected(self) -> None:
        rows = sorted(
            {idx.row() for idx in self.table.selectionModel().selectedRows()},
            reverse=True,
        )
        if not rows:
            return
        sorting = self.table.isSortingEnabled()
        if sorting:
            self.table.setSortingEnabled(False)
        removed = []
        for row in rows:
            key_item = self.table.item(row, KEY_COL)
            if key_item is None:
                continue
            key = key_item.data(Qt.UserRole)
            track = self.tracks.get(key)
            removed.append(track)
            self.table.removeRow(row)
        for track in removed:
            if track is None:
                continue
            key = str(track.path).lower()
            self.tracks.pop(key, None)
            self.rows.pop(key, None)
            if key in self._added:
                self._added.remove(key)
        self._renumber()
        self._rebuild_row_map()
        if sorting:
            self.table.setSortingEnabled(True)
            self._rebuild_row_map()
        if self.panel.track is not None and str(self.panel.track.path).lower() in {
            str(t.path).lower() for t in removed if t is not None
        }:
            self.panel.set_track(None)

        def _undo() -> None:
            for track in removed:
                self._on_track_loaded(track)
            self._update_counts()

        self._push_undo(f"remove {len(removed)} file(s)", _undo)
        self._update_counts()

    def remove_all(self) -> None:
        if not self.tracks:
            return
        answer = QMessageBox.question(
            self,
            "Remove all",
            f"Remove all {len(self.tracks)} track(s) from the list?",
        )
        if answer != QMessageBox.Yes:
            return
        removed = list(self.tracks.values())
        sorting = self.table.isSortingEnabled()
        if sorting:
            self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self.tracks.clear()
        self.rows.clear()
        self._added.clear()
        self._renumber()
        self._rebuild_row_map()
        if sorting:
            self.table.setSortingEnabled(True)
            self._rebuild_row_map()
        self.panel.set_track(None)

        def _undo() -> None:
            for track in removed:
                self._on_track_loaded(track)
            self._update_counts()

        self._push_undo(f"remove all {len(removed)} file(s)", _undo)
        self.signals.log.emit(
            f"Removed all {len(removed)} track(s) from the list."
        )
        self._update_counts()

    def clear_selected(self) -> None:
        rows = {idx.row() for idx in self.table.selectionModel().selectedRows()}
        targets = [
            track
            for key, track in self.tracks.items()
            if self.rows.get(key) in rows
        ]
        self._clear_lyrics_from(targets)

    def _clear_lyrics_from(self, tracks: list[Track]) -> None:
        if not tracks:
            return
        answer = QMessageBox.question(
            self,
            "Clear lyrics",
            f"Remove embedded lyrics from {len(tracks)} file(s)? "
            "This cannot be undone.",
        )
        if answer != QMessageBox.Yes:
            return
        snapshot = [self._snapshot(track) for track in tracks]
        errors = 0
        for track in tracks:
            try:
                tagger.clear_lyrics(track.path)
            except Exception as exc:
                track.mark_error(str(exc))
                errors += 1
            else:
                track.existing_lyrics = None
                track.found_lyrics = None
                track.source = None
                track.status = TrackStatus.MISSING
            self._update_row(track)
        if self.panel.track is not None:
            self.panel.set_track(self.panel.track)
        self._push_undo(f"clear lyrics from {len(tracks)} file(s)",
                        self._make_undo_restore(snapshot))
        self.signals.log.emit(
            f"Cleared lyrics from {len(tracks) - errors} file(s), {errors} failed."
        )
        self._update_counts(f"Cleared lyrics from {len(tracks) - errors} file(s).")

    # ------------------------------------------------------------ search
    def find_lyrics(self) -> None:
        self._find_lyrics(selection_only=True)

    def find_lyrics_all(self) -> None:
        self._find_lyrics(selection_only=False)

    def _find_lyrics(self, selection_only: bool) -> None:
        if not self.sources:
            self.open_settings()
            return
        selected: set[int] = set()
        if selection_only:
            selected = {
                idx.row() for idx in self.table.selectionModel().selectedRows()
            }
        overwrite = bool(self.settings.get("overwrite", False))
        targets: list[Track] = []
        blocked: list[Track] = []
        for key, track in self.tracks.items():
            if selected and self.rows.get(key) not in selected:
                continue
            has_lyrics = (
                track.has_any_lyrics
                or track.status in (TrackStatus.HAS, TrackStatus.SAVED)
            )
            if has_lyrics and not overwrite:
                blocked.append(track)
                continue
            targets.append(track)
        if not targets and blocked:
            answer = QMessageBox.question(
                self,
                "Re-fetch lyrics?",
                f"{len(blocked)} track(s) already have lyrics. Re-fetch and replace them anyway?",
            )
            if answer != QMessageBox.Yes:
                return
            targets = blocked
        if not targets:
            QMessageBox.information(
                self,
                "Nothing to do",
                "No tracks need lyrics. Untick \u201cDon\u2019t overwrite lyrics that "
                "already exist\u201d in Settings to re-fetch tracks that already "
                "have lyrics.",
            )
            return
        self.progress.setVisible(True)
        self.signals.log.emit(f"Finding lyrics for {len(targets)} track(s)\u2026")
        for track in targets:
            track.found_lyrics = None
            track.source = None
            track.error = ""
            self._pending += 1
            self.pool.start(SearchTask(self.signals, track, self.sources))

    def _on_search_done(self, track: Track, lyrics: str, source: str) -> None:
        self._pending = max(0, self._pending - 1)
        track.found_lyrics = lyrics
        track.source = source
        track.status = TrackStatus.FOUND
        track.error = ""
        self._update_row(track)
        if self.panel.track is track:
            self.panel.set_track(track)
        self._update_counts()
        self._finish_search_if_idle()

    def _on_search_failed(self, track: Track, message: str) -> None:
        self._pending = max(0, self._pending - 1)
        track.status = TrackStatus.ERROR if "no lyrics found" not in message else TrackStatus.NOT_FOUND
        track.error = message
        self._update_row(track)
        self._update_counts()
        self._finish_search_if_idle()

    def _finish_search_if_idle(self) -> None:
        if self._pending == 0:
            self.progress.setVisible(False)
            self._update_counts("Search finished.")

    # ------------------------------------------------------------ saving
    def _save_current(self, lyrics: str) -> None:
        track = self.panel.track
        if track is None:
            return
        old = self._snapshot(track)
        if self._write_lyrics(track, lyrics):
            self._push_undo("save lyrics", self._make_undo_restore([old]))
        self.panel.set_track(track)
        self.panel.exit_edit()

    def save_all(self) -> None:
        saved = 0
        errors = 0
        snapshots = []
        for track in self.tracks.values():
            lyrics = track.found_lyrics
            if not lyrics:
                continue
            if track.status is TrackStatus.SAVED:
                continue
            old = self._snapshot(track)
            if self._write_lyrics(track, lyrics):
                saved += 1
                snapshots.append(old)
            else:
                errors += 1
        if snapshots:
            self._push_undo("save all", self._make_undo_restore(snapshots))
        self.signals.log.emit(f"Save All: saved {saved}, {errors} failed.")
        self._update_counts(f"Saved {saved}, {errors} failed.")

    def _write_lyrics(self, track: Track, lyrics: str) -> bool:
        try:
            tagger.write_lyrics(track.path, lyrics)
        except Exception as exc:
            track.mark_error(str(exc))
            self._update_row(track)
            QMessageBox.warning(
                self,
                "Save failed",
                f"Could not write lyrics to:\n{track.path}\n\n{exc}",
            )
            return False
        track.existing_lyrics = lyrics
        track.found_lyrics = lyrics
        track.status = TrackStatus.SAVED
        track.error = ""
        self._update_row(track)
        return True

    # -------------------------------------------------------------- undo
    def _snapshot(self, track: Track) -> tuple:
        return (track, track.existing_lyrics, track.found_lyrics,
                track.source, track.status, track.error)

    def _make_undo_restore(self, snapshot: list[tuple]):
        def _undo() -> None:
            for track, old_existing, old_found, old_source, old_status, old_error in snapshot:
                if old_existing and old_existing.strip():
                    try:
                        tagger.write_lyrics(track.path, old_existing)
                    except Exception:
                        pass
                else:
                    try:
                        tagger.clear_lyrics(track.path)
                    except Exception:
                        pass
                track.existing_lyrics = old_existing
                track.found_lyrics = old_found
                track.source = old_source
                track.status = old_status
                track.error = old_error
                self._update_row(track)
            if self.panel.track is not None:
                self.panel.set_track(self.panel.track)
        return _undo

    def _push_undo(self, label: str, undo_fn) -> None:
        self._undo_stack.append((label, undo_fn))
        if len(self._undo_stack) > MAX_UNDO:
            self._undo_stack.pop(0)

    def undo(self) -> None:
        if not self._undo_stack:
            self._update_counts("Nothing to undo.")
            return
        label, undo_fn = self._undo_stack.pop()
        try:
            undo_fn()
        except Exception as exc:
            QMessageBox.warning(self, "Undo failed", str(exc))
        self.signals.log.emit(f"Undid: {label}.")
        self._update_counts(f"Undid: {label}.")

    # ------------------------------------------------------- vim bindings
    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Leave and watched is self.table.viewport():
            if self._hovered_row >= 0:
                old = self._hovered_row
                self._hovered_row = -1
                self.table.hovered_row = -1
                self._repaint_table_row(old)
            return False
        if event.type() != QEvent.Type.KeyPress:
            return False
        # Never hijack keys while a modal dialog is open (settings, boxes).
        if QApplication.activeModalWidget() is not None:
            return False
        if self.panel.is_editing:
            # While editing lyrics, no vim keys are active. Escape ends edit
            # mode; every other key is delivered to the lyrics editor. The
            # original event is forwarded (never a clone) so native key
            # information reaches the editor.
            if event.key() == Qt.Key_Escape:
                self.panel.exit_edit()
                event.accept()
                return True
            if isinstance(watched, (QLineEdit, QTextEdit, QPlainTextEdit)):
                return False
            if not self.panel.text.hasFocus():
                self.panel.text.setFocus(Qt.OtherFocusReason)
            QApplication.sendEvent(self.panel.text, event)
            event.accept()
            return True
        # Let typing reach editable text inputs (lyrics editor, etc.).
        if isinstance(watched, (QLineEdit, QTextEdit, QPlainTextEdit)) and not watched.isReadOnly():
            return False
        if self._handle_vim_key(event):
            event.accept()
            return True
        return False

    def keyPressEvent(self, event) -> None:
        if self.panel.is_editing:
            # While editing, no vim keys; Escape ends edit mode. The app-wide
            # event filter forwards typing to the editor, so just consume.
            if event.key() == Qt.Key_Escape:
                self.panel.exit_edit()
            event.accept()
            return
        if self._handle_vim_key(event):
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        super().closeEvent(event)

    def _handle_vim_key(self, event) -> bool:
        """Return True when the key event was consumed as a vim binding.

        Matching prefers event.text() (the produced character, so bindings
        work on any keyboard layout) and falls back to the key code for
        synthetic events. Escape is always consumed so it can never
        propagate and close the application.
        """
        if self.panel.is_editing:
            return False
        key = event.key()
        mods = event.modifiers()

        if key == Qt.Key_L and mods & Qt.AltModifier:
            self.panel.toggle_edit()
            return True

        if mods & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier):
            return False

        if key == Qt.Key_Escape:
            if self._vim_mode == "visual":
                self._vim_mode = "normal"
            return True

        text = event.text()
        cmd = text.lower() if text else ""
        if cmd not in VIM_COMMANDS:
            cmd = KEY_COMMANDS.get(key, "")
        if not cmd:
            return False
        return self._run_vim_command(cmd, mods)

    def _run_vim_command(self, cmd: str, mods) -> bool:
        """Execute a resolved vim command; return True when it was handled."""
        if cmd == "g":
            if mods & Qt.ShiftModifier:
                self._vim_g_to_end()
            else:
                self._vim_g_to_top()
            return True
        if cmd == "s":
            if mods & Qt.ShiftModifier:
                self.save_all()
            else:
                return False
            return True
        handler = VIM_BINDINGS[cmd][1]
        if handler is None:
            return False
        getattr(self, handler)()
        return True

    def _vim_save_current(self) -> None:
        self.panel._save()

    def _current_row(self) -> int:
        return self.table.currentRow()

    def _move_cursor(self, row: int) -> None:
        if row < 0 or row >= self.table.rowCount():
            return
        self.table.setCurrentCell(
            row, 1, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows
        )
        self.table.scrollToItem(self.table.item(row, 0))

    def _extend_to(self, row: int) -> None:
        row = max(0, min(row, self.table.rowCount() - 1))
        if self.table.rowCount() == 0:
            return
        top = min(self._visual_anchor, row)
        bottom = max(self._visual_anchor, row)
        selection = QItemSelection(
            self.table.model().index(top, 0),
            self.table.model().index(bottom, len(HEADERS) - 1),
        )
        self.table.selectionModel().select(
            selection, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows
        )
        self.table.selectionModel().setCurrentIndex(
            self.table.model().index(row, 1), QItemSelectionModel.NoUpdate
        )
        self.table.scrollToItem(self.table.item(row, 0))

    def _enter_visual(self) -> None:
        if self.table.rowCount() == 0:
            return
        row = self.table.currentRow()
        if row < 0:
            row = 0
            self.table.setCurrentCell(row, 1)
        self._visual_anchor = row
        self._vim_mode = "visual"
        self._select_single_row(row)

    def _select_single_row(self, row: int) -> None:
        self.table.selectionModel().select(
            self.table.model().index(row, 0),
            QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows,
        )

    def _vim_j(self) -> None:
        if self.table.rowCount() == 0:
            return
        row = min(self.table.currentRow() + 1, self.table.rowCount() - 1)
        if self._vim_mode == "visual":
            self._extend_to(row)
        else:
            self._move_cursor(row)

    def _vim_k(self) -> None:
        if self.table.rowCount() == 0:
            return
        row = self.table.currentRow()
        if row < 0:
            row = 0
        else:
            row = max(0, row - 1)
        if self._vim_mode == "visual":
            self._extend_to(row)
        else:
            self._move_cursor(row)

    def _vim_g_to_top(self) -> None:
        if self._vim_mode == "visual":
            self._extend_to(0)
        else:
            self._move_cursor(0)

    def _vim_g_to_end(self) -> None:
        if self._vim_mode == "visual":
            self._extend_to(self.table.rowCount() - 1)
        else:
            self._move_cursor(self.table.rowCount() - 1)

    # ------------------------------------------------------------- misc
    def open_settings(self) -> None:
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec():
            self._build_sources()

    def open_help(self) -> None:
        shortcuts = [
            (self.add_folder_act.shortcut().toString(), "Open a music folder"),
            (self.add_files_act.shortcut().toString(), "Add music files"),
            (self.find_all_act.shortcut().toString(), "Find lyrics for all tracks"),
            (self.tbar_save_act.shortcut().toString(), "Save all found lyrics"),
            (self.remove_act.shortcut().toString(), "Remove selected files from the list"),
            (self.clear_selected_act.shortcut().toString(), "Remove embedded lyrics from selected files"),
            (self.select_all_act.shortcut().toString(), "Select all tracks"),
            (self.settings_act.shortcut().toString(), "Open Settings"),
            (self.help_act.shortcut().toString(), "Open this help"),
        ]
        HelpDialog(shortcuts, self).exec()

    def _on_row_activated(self, index) -> None:
        key_item = self.table.item(index.row(), KEY_COL)
        if key_item is None:
            return
        key = key_item.data(Qt.UserRole)
        track = self.tracks.get(key)
        if track is not None:
            self.panel.set_track(track)

    def _on_table_entered(self, index) -> None:
        row = index.row()
        if row < 0:
            return
        if row == self._hovered_row:
            return
        old = self._hovered_row
        self._hovered_row = row
        self.table.hovered_row = row
        self._repaint_table_row(old)
        self._repaint_table_row(row)

    def _repaint_table_row(self, model_row: int) -> None:
        if model_row < 0:
            return
        visual = self.table.visualRow(model_row)
        if visual < 0:
            return
        viewport = self.table.viewport()
        viewport.update(
            QRect(
                0,
                self.table.rowViewportPosition(visual),
                viewport.width(),
                self.table.rowHeight(visual),
            )
        )

    def _on_selection_changed(self) -> None:
        if self.panel.is_editing:
            return
        row = self.table.currentRow()
        if row < 0:
            return
        key_item = self.table.item(row, KEY_COL)
        if key_item is None:
            return
        track = self.tracks.get(key_item.data(Qt.UserRole))
        if track is not None and track is not self.panel.track:
            self.panel.set_track(track)

    def _update_row(self, track: Track) -> None:
        key = str(track.path).lower()
        row = self.rows.get(key)
        if row is None:
            return
        status_item = self.table.item(row, COL_STATUS)
        status_item.setText(STATUS_TEXT[track.status])
        status_item.setForeground(COLORS[track.status])
        status_item.setToolTip(track.error or "")
        self.table.item(row, COL_TITLE).setText(track.title)
        self.table.item(row, COL_ARTIST).setText(track.artist)
        self.table.item(row, COL_ALBUM).setText(track.album)
        track_no_item = self.table.item(row, COL_TRACK_NO)
        if track.track_number:
            track_no_item.setData(Qt.DisplayRole, track.track_number)
        else:
            track_no_item.setText("")
        self.table.item(row, COL_SOURCE).setText(track.source or "")

    def _rebuild_row_map(self) -> None:
        """Re-sync ``self.rows`` (path -> row) with the table's current order."""
        self.rows.clear()
        for row in range(self.table.rowCount()):
            key_item = self.table.item(row, KEY_COL)
            if key_item is None:
                continue
            key = key_item.data(Qt.UserRole)
            if key:
                self.rows[key] = row

    def _renumber(self) -> None:
        """Rewrite the # column so the order-added numbers stay 1..N, no gaps."""
        for number, key in enumerate(self._added, start=1):
            row = self.rows.get(key)
            if row is None:
                continue
            index_item = self.table.item(row, COL_INDEX)
            if index_item is not None:
                index_item.setData(Qt.DisplayRole, number)

    def _update_counts(self, message: str = "") -> None:
        total = len(self.tracks)
        if not total:
            self.status_label.setText(message or "")
            self.empty_hint.show()
            return
        self.empty_hint.hide()
        missing = sum(1 for t in self.tracks.values() if t.status is TrackStatus.MISSING)
        found = sum(1 for t in self.tracks.values() if t.status in (TrackStatus.FOUND, TrackStatus.SAVED))
        has = sum(1 for t in self.tracks.values() if t.status is TrackStatus.HAS)
        self.status_label.setText(
            f"{total} tracks \u2014 {has} with lyrics, {missing} missing, {found} found. {message}".strip()
        )
