"""In-app help dialog: keyboard shortcuts, status legend and tips.

The shortcut tables are rendered from the binding registry
(app/keybindings) and from the live QAction shortcuts passed in, so the
documentation stays in sync with the actual bindings.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QTextBrowser,
    QVBoxLayout,
)

from .keybindings import SPECIAL_BINDINGS, VIM_BINDINGS

STATUS_LEGEND = [
    ("\u2713 EMBEDDED", "Lyrics already embedded in the file"),
    ("\u2022 MISSING", "No lyrics in the file yet"),
    ("\u2605 CACHED", "Lyrics found online, not yet saved"),
    ("\u2717 NOT FOUND", "No lyrics found online"),
    ("\u26a0 ERROR", "Search or save failed (see Log)"),
    ("\u2713 SAVED", "Lyrics saved to the file"),
]

TIPS = [
    "Drag & drop music files or folders anywhere on the window to add them.",
    "Click a row to view its lyrics in the side panel.",
    "Open Logs from the \u2630 menu to see scan and search progress, including errors.",
    "LRCLIB works without any credentials; Genius needs free API keys in Settings.",
    "DarkLyrics has no API and is scraped at ~1 request/second; no credentials.",
    "Find Lyrics only targets tracks that don't already have lyrics unless you "
    "untick \u201cDon't overwrite lyrics that already exist\u201d in Settings.",
]


def _esc(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    )


def _rows(bindings: list[tuple[str, str]], mono_keys: bool = False) -> str:
    rows = "".join(
        f"<tr><td><b>{'<tt>' if mono_keys else ''}{_esc(keys)}"
        f"{'</tt>' if mono_keys else ''}</b></td>"
        f"<td>{_esc(description)}</td></tr>"
        for keys, description in bindings
    )
    return f'<table cellpadding="6" cellspacing="0">{rows}</table>'


def _section(title: str, body: str) -> str:
    return f'<h3 style="margin-top:18px;">{_esc(title)}</h3>{body}'


def _tips() -> str:
    rows = "".join(
        f"<tr><td><b>{_esc('\u2022')}</b></td><td>{_esc(tip)}</td></tr>"
        for tip in TIPS
    )
    return '<table style="margin-top:12px;" cellpadding="6" cellspacing="0">' + rows + "</table>"


def build_html(shortcuts: list[tuple[str, str]]) -> str:
    """Assemble the help page.

    ``shortcuts`` holds the standard QAction shortcuts as ``(keys, action)``
    tuples, read live from the actions so they cannot drift out of date.
    """
    vim_bindings = [
        row
        for display_rows, _handler in VIM_BINDINGS.values()
        for row in display_rows
    ]
    special = SPECIAL_BINDINGS + shortcuts
    status = STATUS_LEGEND
    separator = '<hr style="margin-top:10px; margin-bottom:10px;"/>'

    sections = [
        _tips(),
        _section("Vim-style keys", _rows(vim_bindings)),
        _section("Special keys & standard shortcuts", _rows(special)),
        _section("Status column", _rows(status, mono_keys=True)),
    ]
    body = "".join(
        part
        for section in sections
        for part in (section, separator)
    )
    body = body[: -len(separator)]
    parts = [
        "<h2>Tips</h2>",
        "<p>A vim-friendly lyrics finder.</p>",
        body,
    ]
    return "<html><body>" + "".join(parts) + "</body></html>"


class HelpDialog(QDialog):
    def __init__(
        self,
        shortcuts: list[tuple[str, str]],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Help")
        self.setMinimumSize(560, 520)

        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(False)
        self.browser.setHtml(build_html(shortcuts))
        self.browser.document().setDocumentMargin(12)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.browser)
        layout.addWidget(buttons)
