#!/usr/bin/env python3
"""Strip the flat #fcb314 background from the app icon.

Reads the first PNG found in ``packaging/``, flood-fills the yellow
background (including anti-aliased edges touching it) to transparent,
scales the result to 512x512, and writes ``packaging/mlyrics.png``.
Uses only PySide6, which is already a project dependency.
"""

from __future__ import annotations

import sys
from collections import deque
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter

ROOT = Path(__file__).resolve().parent.parent
ICON_DIRS = (ROOT / "packaging",)
OUT_DIR = ROOT / "packaging"
OUT = OUT_DIR / "mlyrics.png"
BG = (252, 195, 20)  # #fcb314
TOL = 48
SIZE = 512


def _in_bounds(img: QImage, x: int, y: int) -> bool:
    return 0 <= x < img.width() and 0 <= y < img.height()


def process(src: Path) -> None:
    img = QImage(str(src))
    if img.isNull():
        raise SystemExit(f"Could not load icon: {src}")
    img = img.convertToFormat(QImage.Format_ARGB32)
    img = img.scaled(
        SIZE, SIZE,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    if img.width() != SIZE or img.height() != SIZE:
        canvas = QImage(SIZE, SIZE, QImage.Format_ARGB32)
        canvas.fill(QColor(0, 0, 0, 0))
        x = (SIZE - img.width()) // 2
        y = (SIZE - img.height()) // 2
        p = QPainter(canvas)
        p.drawImage(x, y, img)
        p.end()
        img = canvas

    buf = memoryview(img.bits())
    w, h = img.width(), img.height()
    bpl = img.bytesPerLine()

    def px(x: int, y: int):
        off = y * bpl + x * 4
        return (buf[off + 2], buf[off + 1], buf[off], buf[off + 3])  # R, G, B, A

    def dist(rgb) -> float:
        dr = rgb[0] - BG[0]
        dg = rgb[1] - BG[1]
        db = rgb[2] - BG[2]
        return (dr * dr + dg * dg + db * db) ** 0.5

    visited = bytearray(w * h)
    queue: deque = deque()

    def seed(x: int, y: int) -> None:
        idx = y * w + x
        if visited[idx]:
            return
        visited[idx] = 1
        queue.append((x, y))

    for x in range(w):
        seed(x, 0)
        seed(x, h - 1)
    for y in range(h):
        seed(0, y)
        seed(w - 1, y)

    removed = 0
    while queue:
        x, y = queue.popleft()
        r, g, b, a = px(x, y)
        if a > 0 and dist((r, g, b)) <= TOL:
            off = y * bpl + x * 4
            buf[off + 3] = 0
            removed += 1
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if _in_bounds(img, nx, ny):
                    seed(nx, ny)
        else:
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if _in_bounds(img, nx, ny):
                    seed(nx, ny)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ok = img.save(str(OUT), "PNG")
    if not ok:
        raise SystemExit(f"Failed to write {OUT}")
    print(f"Processed {src} -> {OUT} ({removed} background pixels removed)")


def main() -> int:
    sources: list[Path] = []
    for icon_dir in ICON_DIRS:
        if icon_dir.is_dir():
            sources = sorted(
                p for p in icon_dir.iterdir()
                if p.suffix.lower() in (".png",) and p.name != OUT.name
            )
            if sources:
                break
    if not sources:
        print(
            "No source PNG found in packaging/ (e.g. packaging/icon-source.png). "
            "Add your icon there and re-run.",
            file=sys.stderr,
        )
        return 1
    process(sources[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
