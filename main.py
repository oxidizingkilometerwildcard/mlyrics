#!/usr/bin/env python3
"""mlyrics - find and embed song lyrics into your music files."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app import colorscheme
from app.main_window import MainWindow


def _resource_path(name: str) -> Path | None:
    """Locate a bundled data file under PyInstaller or the source tree."""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).resolve().parent
    for candidate in (base / name, base / "packaging" / name):
        if candidate.is_file():
            return candidate
    return None


_SYSTEM_QT_PLUGIN_DIRS = (
    "/usr/lib/qt6/plugins",
    "/usr/lib/x86_64-linux-gnu/qt6/plugins",
)


def _add_system_qt_plugin_paths() -> None:
    """Let a frozen app also find system Qt plugins (e.g. kde/qt6ct themes).

    PyInstaller's PySide6 runtime hook restricts ``QT_PLUGIN_PATH`` to the
    bundled plugins, hiding distro-installed platform theme plugins such as
    ``kde`` or ``qt6ct``. Appending the standard system plugin directories
    restores that. The bundled path stays first so bundled plugins win.
    """
    if not getattr(sys, "frozen", False) or not sys.platform.startswith("linux"):
        return
    existing = [p for p in os.environ.get("QT_PLUGIN_PATH", "").split(os.pathsep) if p]
    for plugin_dir in _SYSTEM_QT_PLUGIN_DIRS:
        if Path(plugin_dir).is_dir() and plugin_dir not in existing:
            existing.append(plugin_dir)
    os.environ["QT_PLUGIN_PATH"] = os.pathsep.join(existing)


def main() -> int:
    _add_system_qt_plugin_paths()
    QCoreApplication.setOrganizationName("mlyrics")
    QCoreApplication.setApplicationName("mlyrics")
    app = QApplication(sys.argv)
    theme = colorscheme.load_colors() or colorscheme.from_palette(app.palette())
    # Apply the scheme to the whole application, not just the styled panes.
    # In a frozen build the bundled Qt may reject the distro 'kde' platform
    # theme plugin (version skew after a system Qt update), leaving menus,
    # toolbars and dialogs on the default palette; setting the palette from
    # the parsed scheme keeps the entire window on the KDE colors regardless.
    app.setPalette(colorscheme.widget_palette(theme))
    icon_path = _resource_path("mlyrics.png")
    if icon_path is not None:
        app.setWindowIcon(QIcon(str(icon_path)))
    window = MainWindow(theme=theme)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
