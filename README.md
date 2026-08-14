# mlyrics

A Qt6 desktop app that finds missing lyrics for your music library and embeds
them into the audio files themselves. Works like MediaHuman Lyrics Finder:
pick a folder, hit **Find Lyrics**, review the results, **Save All**.

It is built with PySide6 (Qt6), so it follows your desktop theme automatically
(including the `qt6ct` theme when `QT_QPA_PLATFORMTHEME=qt6ct` is set).

The standalone (frozen) build searches both its bundled Qt plugins and the
system Qt plugin directories, so distro-installed platform themes (`kde`,
`qt6ct`, GTK3) work too. Just make sure `QT_QPA_PLATFORMTHEME` reaches the app
— e.g. via Hyprland's `hl.env`, `~/.config/environment.d/`, or
`/etc/environment`. If your Qt theme needs an Arch system package such as
`kdeintegration` or `qt6ct`, install it on the machine that *runs* the app.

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

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python main.py
```

## Build a standalone binary (no Python needed on the target)

Requires a Linux box (PyInstaller does not cross-compile; build on the same
distro/arch as the target). The bundled icon is taken from the `ico/` folder;
its flat `#fcb314` background is removed automatically by the build.

> **glibc caveat:** the binary is linked against the build machine's libc.
> Standard Arch and most Linux distros use glibc. Do **not** build inside a
> musl-based container (e.g. Alpine) if the target is glibc — the result will
> not run there. Build on the target machine itself for guaranteed
> compatibility.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-build.txt
packaging/build.sh        # -> dist/mlyrics (one-file executable)
```

The default build bundles the Qt from the `PySide6` pip wheel. If your
distro-installed platform theme is rejected by that bundled Qt as
version-incompatible, build against your system Qt instead (bundled Qt == system
Qt, so system plugins always match). Requires the distro's `pyside6`/`qt6-base`
packages (Arch: `sudo pacman -S pyside6`):

```bash
packaging/build_system.sh # -> dist/mlyrics (built with system Qt)
```

## Install on another device

Copy the build output to the target machine (e.g. a USB stick):

```bash
dist/mlyrics
packaging/mlyrics.png
packaging/mlyrics.desktop
```

Then on the target (Arch or any freedesktop Linux):

```bash
packaging/install.sh      # installs to /opt/mlyrics + registers the launcher
```

mlyrics now appears in the app menu with your icon. To uninstall:

```bash
sudo rm -rf /opt/mlyrics && rm ~/.local/share/applications/mlyrics.desktop
```

Note: the one-file binary unpacks to a temp dir on each launch, adding a few
seconds to startup. If that matters, switch `mlyrics.spec` to a `onedir`
build (`COLLECT` + `EXE`) instead.

## Genius token (optional)

LRCLIB works with no setup. To enable the Genius fallback:

1. Go to https://genius.com/api-clients and create a client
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
| `y` | enter selection (visual) mode; `j`/`k`/`g`/`G` extend the selection |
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

Press **F1** (or **Help** in the **\u2630** menu) to open the in-app help with the full
list of hotkeys, the status-column legend and usage tips. The help is generated
from the same binding table the app uses, so it always matches the actual keys.

## Logs

Progress messages land in a popup window instead of a permanent dock: open
**Logs** from the **\u2630** menu in the toolbar. It shows live progress
(folder scans, per-source search attempts, HTTP statuses, hits, and any errors
verbatim), auto-scrolls, and can be cleared with the **Clear** button. If a
Genius search ever fails, the exact error message lands here first, so you can
tell whether the token endpoint, the search API, or the page scrape is the
culprit.

## License

mlyrics is free software released under the **GNU General Public License v3.0**
(GPL-3.0). See the [LICENSE](LICENSE) file for the full text.
