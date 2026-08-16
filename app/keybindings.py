"""Single source of truth for vim-style key bindings.

Both the key dispatcher (MainWindow._handle_vim_key) and the in-app help
dialog read from VIM_BINDINGS, so a binding only ever needs to be defined
here. When a binding is added, removed or relabeled, the Help dialog
updates automatically.
"""

from __future__ import annotations

from PySide6.QtCore import Qt

# cmd -> (display rows, handler method name on MainWindow).
# Each display row is a (keys, description) pair shown in the Help dialog.
# The handler is called with no arguments. The modifier-sensitive commands
# "g" (g/G) and "s" (s/S) are handled directly in
# MainWindow._run_vim_command, so they carry no handler name.
VIM_BINDINGS: dict[str, tuple[list[tuple[str, str]], str | None]] = {
    "j": ([("j", "Move selection down")], "_vim_j"),
    "k": ([("k", "Move selection up")], "_vim_k"),
    "v": (
        [("v", "Enter selection (visual) mode; j/k/g/G extend the selection")],
        "_enter_visual",
    ),
    "g": ([("g", "Go to top"), ("G", "Go to bottom")], None),
    "a": ([("a", "Add music files")], "add_files"),
    "o": ([("o", "Open a music folder")], "add_folder"),
    "f": ([("f", "Find lyrics for the selection")], "find_lyrics"),
    "x": (
        [("x", "Remove embedded lyrics from selected files")],
        "clear_selected",
    ),
    "d": ([("d", "Remove selected files from the list")], "remove_selected"),
    "u": ([("u", "Undo the last clear / save / remove")], "undo"),
    "w": ([("w", "Save the selected track's lyrics")], "_vim_save_current"),
    "s": ([("S", "Save all found lyrics")], None),
}

# The set of commands a key can resolve to.
VIM_COMMANDS: frozenset[str] = frozenset(VIM_BINDINGS)

# Fallback mapping for synthetic events that carry no text():
# key code -> command.
KEY_COMMANDS: dict[int, str] = {
    getattr(Qt, f"Key_{cmd.upper()}"): cmd for cmd in VIM_COMMANDS
}

# Bindings handled outside the vim dispatcher, but still documented.
SPECIAL_BINDINGS: list[tuple[str, str]] = [
    ("Alt+L", "Edit lyrics of the selected track (Esc to finish)"),
    ("Esc", "Leave visual mode or exit lyrics editing"),
]
