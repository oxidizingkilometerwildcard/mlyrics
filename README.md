# mlyrics

A Qt6 desktop app that finds missing lyrics for your music library and embeds
them into the audio files themselves. Works like MediaHuman Lyrics Finder:
pick a folder, hit **Find Lyrics**, review the results, **Save All**.

It is built with PySide6 (Qt6), so it follows your desktop theme automatically
(including the `qt6ct` theme when `QT_QPA_PLATFORMTHEME=qt6ct` is set). See
[Theming](#theming) for details.

## Features

- Recursive folder scan + drag-and-drop, skips duplicates
- Reads Artist/Title/Album and detects existing embedded lyrics
- Non-destructive: never overwrites existing lyrics (unless enabled)
- Multi-source search: **LRCLIB** (no key), **Genius** (free token) and
  **DarkLyrics** (scraped) as fallbacks, in the order you choose in Settings
- Inline editing and manual paste, per-track save or **Save All**
- Embedding support: MP3 (USLT), FLAC/OGG/OPUS (LYRICS), M4A/AAC (\xA9lyr), WMA, APE
- Proxy support (HTTP / SOCKS5)

DarkLyrics is a special case: it has no API, so the app scrapes its public site
politely (~1 request/second, only the pages a track needs) and its lyrics may
only be used for personal, non-commercial purposes per the site's disclaimer.

## Install

### From source (development)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-build.txt
```

Run:

```bash
python main.py
```

### As a desktop app

The project ships a build pipeline that produces a standalone binary and
registers it in your app menu with a `.desktop` launcher. Run it from the
repo root on the machine you want to install mlyrics on:

```bash
packaging/build.sh     # produces dist/mlyrics (needs PyInstaller from requirements-build.txt)
packaging/install.sh   # installs to /opt/mlyrics and registers the app menu entry
```

`install.sh` copies the binary and icon to `/opt/mlyrics`, writes
`mlyrics.desktop` to `~/.local/share/applications/`, and refreshes the desktop
database — launch **mlyrics** from your app menu afterwards.

If the bundled Qt build rejects your distro's platform theme plugins, build
against the system Qt packages instead with `packaging/build_system.sh`
(a venv created with `--system-site-packages`), then run `packaging/install.sh`
as usual.

## Theming

The app follows your desktop theme automatically. If you use `qt6ct`, set
`QT_QPA_PLATFORMTHEME=qt6ct` and make sure the variable reaches the app — e.g.
via Hyprland's `hl.env`, `~/.config/environment.d/`, or `/etc/environment`.

The standalone (frozen) build searches both its bundled Qt plugins and the
system Qt plugin directories, so distro-installed platform themes such as `kde`
and `qt6ct` work too. If your Qt theme needs an Arch system package such as
`kdeintegration` or `qt6ct`, install it on the machine that *runs* the app.

If the bundled Qt (pip PySide6) is a different minor version than the system
Qt, Qt rejects the distro platform-theme plugin and the frozen app loses KDE
colors in its menus/toolbars. mlyrics compensates by parsing your
`~/.config/kdeglobals` colorscheme directly and applying it app-wide, so the
window stays on your scheme either way. For fully native rendering (Breeze
style, not just colors), build against the system Qt with
`packaging/build_system.sh` (requires `pyside6` and `qt6-base` from pacman)
instead of `packaging/build.sh`, then install normally.

## Genius token (optional)

LRCLIB works with no setup. To enable the Genius fallback:

1. Go to <https://genius.com/api-clients> and create a client
2. Copy the **Client Access Token**
3. In mlyrics: **Settings** -> paste the token

## Usage

1. **Add Folder** (or drag a folder onto the window)
2. Select tracks and press **Find Lyrics** (or find for all missing tracks)
3. Double-click a track to review its lyrics in the right panel; click **Edit** to fix
4. **Save All** embeds all found lyrics into the files

## Keyboard shortcuts

The app is vim-friendly.

| Key | Action |
| --- | ------ |
| `j` / `k` | move selection down / up |
| `v` | enter selection (visual) mode; `j`/`k`/`g`/`G` extend the selection |
| `Esc` | leave visual mode (or exit lyrics editing) |
| `g` / `G` | go to top / bottom (select to top / bottom in visual mode) |
| `a` | add music files |
| `o` | open a music folder |
| `f` | find lyrics for the selection |
| `x` | clear lyrics from selected files |
| `d` | remove selected files from the list |
| `u` | undo the last clear / save / remove |
| `w` | save the selected track's lyrics (the current edit) |
| `S` | save all found lyrics |
| `Alt+L` | edit lyrics of the selected track (`Esc` to finish) |

Standard shortcuts still work: `Ctrl+A` select all, `Ctrl+F` find, `Ctrl+S` save all, `Ctrl+O` folder, `Ctrl+N` files, `Ctrl+X` clear, `Ctrl+Shift+,` settings, `Delete` remove.

Press **F1** (or **Help** in the toolbar menu) to open the in-app help with the full
list of hotkeys, the status-column legend and usage tips. The help is generated
from the same binding table the app uses, so it always matches the actual keys.

## Logs

Progress messages land in a popup window instead of a permanent dock: open
**Logs** from the toolbar menu. It shows live progress
(folder scans, per-source search attempts, HTTP statuses, hits, and any errors
verbatim), auto-scrolls, and can be cleared with the **Clear** button. If a
Genius search ever fails, the exact error message lands here first, so you can
tell whether the token endpoint, the search API, or the page scrape is the
culprit.

## License

mlyrics is free software released under the **GNU General Public License v3.0**
(GPL-3.0). See the [LICENSE](LICENSE) file for the full text.
