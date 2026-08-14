"""Headless smoke test for the mlyrics GUI.

Runs with QT_QPA_PLATFORM=offscreen, so no display is needed:

    QT_QPA_PLATFORM=offscreen python tests/smoke_test.py
"""

from __future__ import annotations

import os
import sys
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QToolBar

from app.main_window import MainWindow, KEY_COL
from app.tagger import write_lyrics, read_lyrics
from app.track_model import Track, TrackStatus


def make_mp3(path: Path) -> None:
    header = b"\xff\xfb\x90\x00"
    path.write_bytes(header + b"\x00" * (417 - 4))


def main() -> int:
    app = QApplication([])
    window = MainWindow()

    # --- simulate a scanned track without lyrics ---
    # bottom bar: empty-state hint is shown before any tracks are loaded
    assert not window.empty_hint.isHidden()
    assert not hasattr(window, "mode_label")  # vim indicator removed
    mp3 = Path("/tmp/mlyrics_smoke.mp3")
    make_mp3(mp3)
    track = Track(path=mp3, artist="Fleetwood Mac", title="The Chain",
                  album="Rumours", duration=271.0)
    window._on_track_loaded(track)
    assert track.path in {t.path for t in window.tracks.values()}

    # --- simulate a successful search result ---
    lyrics = "Listen to the wind blow\nWatch the sun rise"
    window.signals.search_done.emit(track, lyrics, "LRCLIB")
    assert track.status is TrackStatus.FOUND
    assert track.found_lyrics == lyrics
    window.panel.set_track(track)  # user double-clicks the row
    assert window.panel.text.toPlainText() == lyrics

    # --- edit + save ---
    window.panel.set_track(track)
    window.panel.toggle_edit()
    window.panel.text.setPlainText("Edited line one\nEdited line two")
    window.panel._save()
    assert track.status is TrackStatus.SAVED
    assert read_lyrics(mp3) == "Edited line one\nEdited line two"

    # --- save_all path (rewrite) ---
    mp3b = Path("/tmp/mlyrics_smoke_b.mp3")
    make_mp3(mp3b)
    track2 = Track(path=mp3b, artist="Fleetwood Mac", title="Dreams")
    window._on_track_loaded(track2)
    window.signals.search_done.emit(track2, "Dreams lyrics here", "LRCLIB")
    window.save_all()
    assert read_lyrics(mp3b) == "Dreams lyrics here"

    # --- search-failed path ---
    mp3c = Path("/tmp/mlyrics_smoke_c.mp3")
    make_mp3(mp3c)
    track3 = Track(path=mp3c, artist="A", title="B")
    window._on_track_loaded(track3)
    window.signals.search_failed.emit(track3, "no lyrics found")
    assert track3.status is TrackStatus.NOT_FOUND

    # --- count summary ---
    window._update_counts()
    assert window.empty_hint.isHidden()

    # edit/revert/save live in the bottom bar, not the lyrics panel
    assert window.panel.edit_btn.parent() is window.bottom_bar
    assert window.panel.revert_btn.parent() is window.bottom_bar
    assert window.panel.save_btn.parent() is window.bottom_bar

    # --- toolbar structure (no menu bar) ---
    assert len(window.menuBar().actions()) == 0
    assert window.find_all_act.shortcut().toString() == "Ctrl+F"
    assert window.tbar_save_act.shortcut().toString() == "Ctrl+S"
    assert window.settings_act.shortcut().toString() == "Ctrl+Shift+,"
    assert window.help_act.shortcut().toString() == "F1"
    toolbar_actions = [a.text() for a in window.findChildren(QToolBar)[0].actions()]
    for label in ("Add Folder\u2026", "Add Files\u2026", "Save",
                  "Remove Selected", "Clear Lyrics from Selected"):
        assert label in toolbar_actions, label

    # hamburger menu holds the remaining actions, in order
    menu_items = [a.text() for a in window.main_menu.actions() if not a.isSeparator()]
    assert menu_items == [
        "Add Folder\u2026",
        "Add Files\u2026",
        "Find Lyrics for All",
        "Save All",
        "Remove All",
        "Logs",
        "Settings\u2026",
        "Help",
    ], menu_items

    # Clear Lyrics icon is recolored to the negative-text color
    img = window.clear_selected_act.icon().pixmap(24, 24).toImage()
    assert not img.isNull()
    assert any(
        img.pixelColor(x, y).getRgb() == (218, 68, 83, 255)
        for y in range(img.height())
        for x in range(img.width())
    ), "Clear Lyrics icon must be recolored with the negative-text color"

    # Remove Selected icon is tinted with the same negative-text color
    img = window.remove_act.icon().pixmap(24, 24).toImage()
    assert not img.isNull()
    assert any(
        img.pixelColor(x, y).getRgb() == (218, 68, 83, 255)
        for y in range(img.height())
        for x in range(img.width())
    ), "Remove Selected icon must be tinted with the negative-text color"

    # help dialog content is generated from the live bindings
    from app.help_dialog import build_html
    from app.keybindings import SPECIAL_BINDINGS, VIM_BINDINGS

    html = build_html(
        [(window.add_folder_act.shortcut().toString(), "Open a music folder")]
    )
    for display_rows, _handler in VIM_BINDINGS.values():
        for _label, description in display_rows:
            assert description in html, description
    for _keys, description in SPECIAL_BINDINGS:
        assert description in html, description
    assert "Ctrl+O" in html

    # --- vim bindings ---
    def press(key, mods=Qt.KeyboardModifier.NoModifier):
        ev = QKeyEvent(QKeyEvent.Type.KeyPress, key, mods)
        window.keyPressEvent(ev)

    press(Qt.Key_G)
    assert window.table.currentRow() == 0
    press(Qt.Key_J)
    assert window.table.currentRow() == 1
    press(Qt.Key_K)
    assert window.table.currentRow() == 0

    press(Qt.Key_Y)  # enter visual mode
    assert window._vim_mode == "visual"
    press(Qt.Key_J)
    press(Qt.Key_J)
    assert len(window.table.selectionModel().selectedRows()) == 3
    press(Qt.Key_Escape)
    assert window._vim_mode == "normal"
    assert len(window.table.selectionModel().selectedRows()) == 3

    # G goes to bottom, g goes to top
    press(Qt.Key_G, Qt.KeyboardModifier.ShiftModifier)
    assert window.table.currentRow() == 2
    press(Qt.Key_G)
    assert window.table.currentRow() == 0

    # Alt+L toggles lyrics editing
    assert not window.panel.is_editing
    press(Qt.Key_L, Qt.KeyboardModifier.AltModifier)
    assert window.panel.is_editing
    window.panel.exit_edit()
    assert not window.panel.is_editing

    # event filter path: real key events delivered to the focused table
    window.table.setFocus()
    app.processEvents()
    QTest.keyClick(window.table, Qt.Key_J)
    app.processEvents()
    assert window.table.currentRow() == 1, window.table.currentRow()

    # typing guard: while editing, letter keys must reach the lyrics editor
    press(Qt.Key_L, Qt.KeyboardModifier.AltModifier)
    assert window.panel.is_editing
    window.panel.text.setPlainText("")
    window.panel.text.setFocus()
    app.processEvents()
    QTest.keyClick(window.panel.text, Qt.Key_J)
    app.processEvents()
    assert window.panel.text.toPlainText() == "j", window.panel.text.toPlainText()
    window.panel.exit_edit()

    # forwarding: typing while focus stays on the table reaches the editor
    press(Qt.Key_L, Qt.KeyboardModifier.AltModifier)
    assert window.panel.is_editing
    window.panel.text.setPlainText("")
    window.table.setFocus()
    app.processEvents()
    QTest.keyClick(window.table, Qt.Key_J)
    app.processEvents()
    assert window.panel.text.toPlainText() == "j", window.panel.text.toPlainText()
    window.panel.exit_edit()

    # fallback: keys whose event carries no text() still insert printable
    # characters (platforms like some Wayland sessions)
    window.panel.enter_edit()
    window.panel.text.setPlainText("")
    empty_ev = QKeyEvent(
        QKeyEvent.Type.KeyPress, Qt.Key_J, Qt.KeyboardModifier.NoModifier
    )
    app.sendEvent(window.panel.text, empty_ev)
    assert window.panel.text.toPlainText() == "j", window.panel.text.toPlainText()
    shift_ev = QKeyEvent(
        QKeyEvent.Type.KeyPress, Qt.Key_J, Qt.KeyboardModifier.ShiftModifier
    )
    app.sendEvent(window.panel.text, shift_ev)
    assert window.panel.text.toPlainText() == "jJ", window.panel.text.toPlainText()
    window.panel.exit_edit()

    # unconsumed keys must not recurse through the forwarding path: an
    # empty-text key the editor cannot insert (here F5) is forwarded to the
    # editor, must be accepted there, and must not loop back into the filter
    window.panel.enter_edit()
    window.panel.text.setPlainText("")
    window.table.setFocus()
    app.processEvents()
    for _ in range(200):
        unconsumed = QKeyEvent(
            QKeyEvent.Type.KeyPress, Qt.Key_F5, Qt.KeyboardModifier.NoModifier
        )
        app.sendEvent(window.table, unconsumed)
        app.processEvents()
    assert window.panel.text.toPlainText() == "", window.panel.text.toPlainText()
    assert window.panel.is_editing
    window.panel.exit_edit()

    # w (vim) after editing + Esc must save the current editor content
    window.panel.set_track(track)
    window.panel.enter_edit()
    window.panel.text.setPlainText("Vim edit one\nVim edit two")
    app.sendEvent(
        window,
        QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key_Escape, Qt.KeyboardModifier.NoModifier),
    )
    app.processEvents()
    assert not window.panel.is_editing
    app.sendEvent(
        window,
        QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key_W, Qt.KeyboardModifier.NoModifier),
    )
    app.processEvents()
    assert read_lyrics(mp3) == "Vim edit one\nVim edit two", read_lyrics(mp3)

    # find_lyrics must not override existing lyrics by default; only when
    # the "overwrite" setting is enabled may it target tracks with lyrics
    window.settings._qs.remove("overwrite")
    assert window.settings.get("overwrite") is False, "overwrite must default off"
    window.settings.set("overwrite", False)
    started: list = []
    real_pool = window.pool

    class _FakePool:
        def start(self, task) -> None:
            started.append(task)

    window.pool = _FakePool()  # type: ignore[assignment]
    window.table.clearSelection()
    with mock.patch("app.main_window.QMessageBox.information"):
        window.find_lyrics()
    assert len(started) == 1, "only tracks without lyrics may be targeted"
    assert started[0].track is track3, started[0].track.display_name

    # selecting a track that already has lyrics must offer a force re-fetch
    started.clear()
    window.table.clearSelection()
    window.table.selectRow(window.rows[str(track2.path).lower()])
    with mock.patch(
        "app.main_window.QMessageBox.question", return_value=QMessageBox.Yes
    ):
        window.find_lyrics()
    assert len(started) == 1
    assert started[0].track is track2
    started.clear()
    with mock.patch(
        "app.main_window.QMessageBox.question", return_value=QMessageBox.No
    ):
        window.find_lyrics()
    assert started == [], "declining the prompt must not search"
    window.table.clearSelection()

    window.settings.set("overwrite", True)
    started.clear()
    window.find_lyrics()
    assert len(started) == len(window.tracks)
    window.settings.set("overwrite", False)
    window.pool = real_pool

    # Shift+S (vim) triggers Save All
    window.panel.set_track(track2)
    track2.found_lyrics = "Shift save lyrics"
    track2.existing_lyrics = None
    track2.status = TrackStatus.FOUND
    window._update_row(track2)
    app.sendEvent(
        window,
        QKeyEvent(
            QKeyEvent.Type.KeyPress,
            Qt.Key_S,
            Qt.KeyboardModifier.ShiftModifier,
        ),
    )
    app.processEvents()
    assert read_lyrics(mp3b) == "Shift save lyrics", read_lyrics(mp3b)

    # Esc must never close the window
    window.show()
    app.processEvents()
    assert window.isVisible()
    QTest.keyClick(window.table, Qt.Key_Escape)
    app.processEvents()
    assert window.isVisible(), "Escape must not close the application"

    # lyrics pane content is vertically aligned with the table cells:
    # the track-name row takes the column-header height, the text edit starts
    # right below the header and ends flush with the table's bottom edge
    assert window.panel.title_label.height() == window.table.horizontalHeader().height()
    hdr_bottom = window.table.horizontalHeader().mapToGlobal(
        window.table.horizontalHeader().rect().bottomLeft()
    ).y()
    text_top = window.panel.text.mapToGlobal(window.panel.text.rect().topLeft()).y()
    assert abs(text_top - hdr_bottom) <= 1, (text_top, hdr_bottom)
    text_bottom = window.panel.text.mapToGlobal(
        window.panel.text.rect().bottomLeft()
    ).y()
    table_bottom = window.table.mapToGlobal(window.table.rect().bottomLeft()).y()
    assert abs(table_bottom - text_bottom) <= 1, (table_bottom, text_bottom)

    # log popup: emitted messages land in the buffer and the open dialog
    window.signals.log.emit("hello from test")
    assert "hello from test" in window._log_lines
    assert window.log_dialog is None or not window.log_dialog.isVisible()
    window.open_log()
    app.processEvents()
    assert window.log_dialog is not None and window.log_dialog.isVisible()
    assert "hello from test" in window.log_dialog.view.toPlainText()
    window.log_dialog.reject()
    window._clear_log_buffer()
    assert window._log_lines == []

    # u with empty undo stack must not crash
    window.undo()

    # --- select all + remove selected (UI only) ---
    window.select_all()
    window.remove_selected()
    assert len(window.tracks) == 0
    assert window.table.rowCount() == 0

    # --- re-add and clear lyrics from all files ---
    track.track_number = 13
    track2.track_number = 1
    for path, trk in [(mp3, track), (mp3b, track2), (mp3c, track3)]:
        window._on_track_loaded(trk)
    with mock.patch(
        "app.main_window.QMessageBox.question", return_value=QMessageBox.Yes
    ):
        window.clear_all()
    assert read_lyrics(mp3) is None
    assert read_lyrics(mp3b) is None
    for t in window.tracks.values():
        assert t.status is TrackStatus.MISSING

    # --- table headers ---
    headers = [
        window.table.horizontalHeaderItem(i).text()
        for i in range(window.table.columnCount())
    ]
    assert headers == ["#", "Title", "Artist", "Album", "Track No.", "Source", "Status"]

    # --- # column: order-added, ascending, contiguous ---
    nums = [
        window.table.item(r, 0).data(Qt.DisplayRole)
        for r in range(window.table.rowCount())
    ]
    assert nums == [1, 2, 3], nums

    # --- numeric sorting by Track No. (column 4) ---
    window.table.sortItems(4, Qt.AscendingOrder)
    order = [
        window.table.item(r, KEY_COL).data(Qt.UserRole)
        for r in range(window.table.rowCount())
    ]
    assert order == [
        str(track3.path).lower(),
        str(track2.path).lower(),
        str(track.path).lower(),
    ], order
    for key in order:
        assert window.rows[key] == order.index(key)

    # --- re-sort by #: back to order-added ---
    window.table.sortItems(0, Qt.AscendingOrder)
    nums = [
        window.table.item(r, 0).data(Qt.DisplayRole)
        for r in range(window.table.rowCount())
    ]
    assert nums == [1, 2, 3], nums

    # --- removing a track renumbers # with no gaps ---
    window.table.clearSelection()
    window.table.selectRow(0)
    window.remove_selected()
    nums = [
        window.table.item(r, 0).data(Qt.DisplayRole)
        for r in range(window.table.rowCount())
    ]
    assert nums == [1, 2], nums
    assert len(window.tracks) == 2

    print("GUI SMOKE TEST PASSED")
    window.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
