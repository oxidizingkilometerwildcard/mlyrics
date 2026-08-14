"""Unit tests for app/colorscheme.py.

Runs headless with QT_QPA_PLATFORM=offscreen:

    QT_QPA_PLATFORM=offscreen python3 tests/colorscheme_test.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem

from app import colorscheme

_FAILED = 0
_MAGISPLASMA = """\
[Colors:Window]
BackgroundAlternate=#141415
BackgroundNormal=#141415
ForegroundNormal=#fcfdff

[Colors:View]
BackgroundAlternate=#141415
BackgroundNormal=#141415
ForegroundNormal=#fefefe

[Colors:Button]
BackgroundAlternate=#141415
BackgroundNormal=#323236
ForegroundNormal=#fefefe

[Colors:Selection]
BackgroundAlternate=#ff1919
BackgroundNormal=#185f9d
ForegroundNormal=#fefefe
"""


def check(label: str, cond: bool) -> None:
    global _FAILED
    if cond:
        print(f"  ok: {label}")
    else:
        _FAILED += 1
        print(f"FAIL: {label}")


def _schemes_dir() -> Path:
    return colorscheme._bundle_dir()


def test_parse_color_formats() -> None:
    print("parse_color_formats")
    check("hex form", colorscheme._parse_color("#141415") == QColor("#141415"))
    check("rgb form", colorscheme._parse_color("205,100,101") == QColor(205, 100, 101))
    check("garbage is rejected", colorscheme._parse_color("nope") is None)


def test_parse_breeze_classic() -> None:
    print("parse_breeze_classic")
    colors = colorscheme.parse_colors_file(_schemes_dir() / "BreezeClassic.colors")
    check("file parses", colors is not None)
    if colors is None:
        return
    check("base is #fcfcfc", colors.base == QColor("#fcfcfc"))
    check("header (button) is #eff0f1", colors.button == QColor("#eff0f1"))
    check("text is #232627", colors.text == QColor("#232627"))
    check("border is #eff0f1", colors.alternate_base == QColor("#eff0f1"))
    check("base contrasts with window", colors.base != colors.window)


def test_parse_breeze_dark() -> None:
    print("parse_breeze_dark")
    colors = colorscheme.parse_colors_file(_schemes_dir() / "BreezeDark.colors")
    check("file parses", colors is not None)
    if colors is None:
        return
    check("base is #141618", colors.base == QColor("#141618"))
    check("header (button) is #292c30", colors.button == QColor("#292c30"))
    check("text is #fcfcfc", colors.text == QColor("#fcfcfc"))


def test_parse_magisplasma_hex() -> None:
    print("parse_magisplasma_hex")
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "Magisplasmacolors.colors"
        path.write_text(_MAGISPLASMA, encoding="utf-8")
        colors = colorscheme.parse_colors_file(path)
    check("file parses", colors is not None)
    if colors is None:
        return
    check("base is #141415", colors.base == QColor("#141415"))
    check("window is #141415", colors.window == QColor("#141415"))
    check("no differentiation (base == window)", colors.base == colors.window)
    check("header (button) is #323236", colors.button == QColor("#323236"))


def test_dim() -> None:
    print("dim")
    mid = colorscheme.dim(QColor("#000000"), QColor("#ffffff"), 0.5)
    check("midpoint blend", mid == QColor(128, 128, 128))
    same = colorscheme.dim(QColor("#123456"), QColor("#123456"), 0.9)
    check("blend toward base", same == QColor("#123456"))


def _breeze_palette() -> QPalette:
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Base, QColor("#fcfcfc"))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#eff0f1"))
    pal.setColor(QPalette.ColorRole.Text, QColor("#232627"))
    pal.setColor(QPalette.ColorRole.Window, QColor("#eff0f1"))
    pal.setColor(QPalette.ColorRole.WindowText, QColor("#232627"))
    pal.setColor(QPalette.ColorRole.Button, QColor("#eff0f1"))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor("#232627"))
    pal.setColor(QPalette.ColorRole.Highlight, QColor("#3daee9"))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    return pal


def test_from_palette() -> None:
    print("from_palette")
    colors = colorscheme.from_palette(_breeze_palette())
    check("base", colors.base == QColor("#fcfcfc"))
    check("header (button)", colors.button == QColor("#eff0f1"))
    check("text", colors.text == QColor("#232627"))
    check("highlight", colors.highlight == QColor("#3daee9"))


def test_active_scheme_detection() -> None:
    print("active_scheme_detection")
    old_xdg = os.environ.get("XDG_CONFIG_HOME")
    with tempfile.TemporaryDirectory() as td:
        cfg = Path(td)
        os.environ["XDG_CONFIG_HOME"] = cfg.as_posix()
        (cfg / "kdeglobals").write_text(
            "[General]\nColorScheme=BreezeDark\n", encoding="utf-8"
        )
        check("kdeglobals name is read", colorscheme._scheme_name() == "BreezeDark")
        resolved = colorscheme.resolve_scheme_file()
        check(
            "resolves to a .colors file",
            resolved is not None and resolved.name == "BreezeDark.colors",
        )

        qt6ct = cfg / "qt6ct"
        qt6ct.mkdir()
        (qt6ct / "qt6ct.conf").write_text(
            "[Appearance]\ncolor_scheme_path=/tmp/custom.colors\n",
            encoding="utf-8",
        )
        check(
            "qt6ct explicit path wins",
            colorscheme._qt6ct_scheme_path() == Path("/tmp/custom.colors"),
        )

        (cfg / "kdeglobals").unlink()
        (cfg / "qt6ct" / "qt6ct.conf").write_text(
            "[Appearance]\ncolor_scheme=Magisplasmacolors\n", encoding="utf-8"
        )
        check("qt6ct name fallback", colorscheme._scheme_name() == "Magisplasmacolors")

        (cfg / "qt6ct" / "qt6ct.conf").unlink()
        check("no config -> no scheme", colorscheme._scheme_name() is None)
    if old_xdg is None:
        os.environ.pop("XDG_CONFIG_HOME", None)
    else:
        os.environ["XDG_CONFIG_HOME"] = old_xdg


def _render_table(app: QApplication, colors) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    table = QTableWidget(2, 2)
    table.setHorizontalHeaderLabels(["A", "B"])
    table.setItem(0, 0, QTableWidgetItem("x"))
    table.setStyleSheet(colorscheme.table_stylesheet(colors))
    table.setPalette(colorscheme.widget_palette(colors))
    table.resize(300, 200)
    table.show()
    app.processEvents()
    img = table.grab().toImage()
    cell = img.pixelColor(100, 60).getRgb()[:3]
    hdr = img.pixelColor(220, 6).getRgb()[:3]
    table.close()
    return tuple(cell), tuple(hdr)


def test_rendered_breeze_classic(app: QApplication) -> None:
    print("rendered_breeze_classic")
    colors = colorscheme.parse_colors_file(_schemes_dir() / "BreezeClassic.colors")
    cell, hdr = _render_table(app, colors)
    check("cell bg renders #fcfcfc", cell == (252, 252, 252))
    check("header renders #eff0f1", hdr == (239, 240, 241))


def test_rendered_magisplasma(app: QApplication) -> None:
    print("rendered_magisplasma")
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "Magisplasmacolors.colors"
        path.write_text(_MAGISPLASMA, encoding="utf-8")
        colors = colorscheme.parse_colors_file(path)
    cell, hdr = _render_table(app, colors)
    check("cell bg renders #141415", cell == (20, 20, 21))
    check("header renders #323236", hdr == (50, 50, 54))


def test_text_stylesheet_uses_base(app: QApplication) -> None:
    print("text_stylesheet_uses_base")
    colors = colorscheme.parse_colors_file(_schemes_dir() / "BreezeDark.colors")
    qss = colorscheme.text_stylesheet(colors, "QPlainTextEdit")
    from PySide6.QtWidgets import QPlainTextEdit

    edit = QPlainTextEdit()
    edit.setStyleSheet(qss)
    edit.setPalette(colorscheme.widget_palette(colors))
    edit.resize(200, 100)
    edit.show()
    app.processEvents()
    img = edit.grab().toImage()
    bg = img.pixelColor(20, 20).getRgb()[:3]
    edit.close()
    check("log pane renders #141618", tuple(bg) == (20, 22, 24))


def test_live_update_on_palette_change(app: QApplication) -> None:
    print("live_update_on_palette_change")
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "Magisplasmacolors.colors"
        path.write_text(_MAGISPLASMA, encoding="utf-8")
        magi = colorscheme.parse_colors_file(path)

    from app.main_window import MainWindow

    win = MainWindow(theme=magi)
    win.show()
    app.processEvents()
    win.open_log()
    app.processEvents()

    def sample():
        img = win.table.grab().toImage()
        cell = img.pixelColor(
            win.table.width() // 2, win.table.height() // 2
        ).getRgb()[:3]
        hdr = img.pixelColor(win.table.width() // 2, 6).getRgb()[:3]
        log = win.log_dialog.view.grab().toImage()
        logbg = log.pixelColor(
            win.log_dialog.view.width() // 2,
            max(20, win.log_dialog.view.height() // 2),
        ).getRgb()[:3]
        ly = win.panel.text.grab().toImage()
        lybg = ly.pixelColor(
            win.panel.text.width() // 2, win.panel.text.height() // 2
        ).getRgb()[:3]
        return tuple(cell), tuple(hdr), tuple(logbg), tuple(lybg)

    cell, hdr, logbg, lybg = sample()
    check("before: cell #141415", cell == (20, 20, 21))
    check("before: header #323236", hdr == (50, 50, 54))
    check("before: log #141415", logbg == (20, 20, 21))
    check("before: lyrics #141415", lybg == (20, 20, 21))
    btn = win.panel.save_btn.palette().color(QPalette.ColorRole.Button).name()
    check("before: save button #323236", btn == "#323236")

    app.setPalette(_breeze_palette())
    app.processEvents()

    cell, hdr, logbg, lybg = sample()
    check("after: cell #fcfcfc", cell == (252, 252, 252))
    check("after: header #eff0f1", hdr == (239, 240, 241))
    check("after: log #fcfcfc", logbg == (252, 252, 252))
    check("after: lyrics #fcfcfc", lybg == (252, 252, 252))
    btn = win.panel.save_btn.palette().color(QPalette.ColorRole.Button).name()
    check("after: save button #eff0f1", btn == "#eff0f1")
    win.log_dialog.close()
    win.close()


def main() -> int:
    test_parse_color_formats()
    test_parse_breeze_classic()
    test_parse_breeze_dark()
    test_parse_magisplasma_hex()
    test_dim()
    test_from_palette()
    test_active_scheme_detection()

    app = QApplication([])
    test_rendered_breeze_classic(app)
    test_rendered_magisplasma(app)
    test_text_stylesheet_uses_base(app)
    test_live_update_on_palette_change(app)

    if _FAILED:
        print(f"\n{_FAILED} check(s) FAILED")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
