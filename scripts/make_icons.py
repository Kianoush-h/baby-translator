"""Render app/frontend/favicon.svg to the PNG icons the web manifest and iOS need.

The favicon is three shapes (rounded teal square, white arch, white dot), so
they are drawn here directly with numpy at 4x and averaged down; no image
library is needed. Run from the repository root:

    app/backend/.venv/Scripts/python.exe scripts/make_icons.py

| File | Size | Use |
| --- | --- | --- |
| icons/icon-192.png | 192 | manifest, home screen |
| icons/icon-512.png | 512 | manifest, splash |
| icons/icon-maskable-512.png | 512 | manifest `purpose: maskable`: full-bleed teal, glyph inside the 80 percent safe zone |
| icons/apple-touch-icon.png | 180 | iOS home screen (iOS rounds the corners itself, so the square is full-bleed) |
"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "frontend" / "icons"
TEAL = (0x2F, 0x6F, 0x6D)
SUPER = 4                      # supersampling factor


def grid(size: int, scale: float, offset: float) -> tuple[np.ndarray, np.ndarray]:
    """Pixel-centre coordinates in favicon units (64 x 64 viewBox) for a size px canvas."""
    n = size * SUPER
    px = (np.arange(n) + 0.5) / SUPER          # in output pixels
    u = (px - offset) / scale                  # favicon units
    return np.meshgrid(u, u)


def rounded_square(x: np.ndarray, y: np.ndarray, radius: float) -> np.ndarray:
    dx = np.maximum(np.abs(x - 32) - (32 - radius), 0)
    dy = np.maximum(np.abs(y - 32) - (32 - radius), 0)
    return np.hypot(dx, dy) <= radius


def bezier(p0, p1, p2, p3, n=400) -> np.ndarray:
    t = np.linspace(0, 1, n)[:, None]
    return ((1 - t) ** 3) * p0 + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * (t ** 2) * p2 + (t ** 3) * p3


def arch_points() -> np.ndarray:
    """The favicon path M14 40 c4-10 10-16 18-16 s14 6 18 16, as points along it."""
    a = bezier(np.array([14, 40.0]), np.array([18, 30.0]), np.array([24, 24.0]), np.array([32, 24.0]))
    # `s` reflects the previous control point about the current point: (32,24) - ((24,24) - (32,24)) = (40,24)
    b = bezier(np.array([32, 24.0]), np.array([40, 24.0]), np.array([46, 30.0]), np.array([50, 40.0]))
    return np.vstack([a, b])


def stroke_mask(x: np.ndarray, y: np.ndarray, points: np.ndarray, half_width: float) -> np.ndarray:
    """Pixels within half_width of the polyline (round caps and joins come for free)."""
    mask = np.zeros(x.shape, dtype=bool)
    unit = x[0, 1] - x[0, 0]                   # favicon units per supersampled pixel
    r = int(np.ceil(half_width / unit)) + 1
    for px, py in points:
        cx = int(round((px - x[0, 0]) / unit))
        cy = int(round((py - y[0, 0]) / unit))
        xs, xe = max(cx - r, 0), min(cx + r + 1, x.shape[1])
        ys, ye = max(cy - r, 0), min(cy + r + 1, x.shape[0])
        if xs >= xe or ys >= ye:
            continue
        sub = np.hypot(x[ys:ye, xs:xe] - px, y[ys:ye, xs:xe] - py) <= half_width
        mask[ys:ye, xs:xe] |= sub
    return mask


def render(size: int, maskable: bool = False, full_bleed: bool = False) -> np.ndarray:
    """RGBA uint8 array of the icon at `size` pixels."""
    if maskable:
        scale, offset = size * 0.8 / 64, size * 0.1        # glyph inside the safe zone
    else:
        scale, offset = size / 64, 0.0
    x, y = grid(size, scale, offset)
    n = size * SUPER
    if maskable or full_bleed:
        back = np.ones((n, n), dtype=bool)
    else:
        back = rounded_square(x, y, 14)
    glyph = stroke_mask(x, y, arch_points(), 2.5) | (np.hypot(x - 32, y - 24) <= 4)
    glyph &= back
    rgba = np.zeros((n, n, 4), dtype=np.float32)
    rgba[back] = (*TEAL, 255)
    rgba[glyph] = (255, 255, 255, 255)
    small = rgba.reshape(size, SUPER, size, SUPER, 4).mean(axis=(1, 3))
    return np.clip(np.round(small), 0, 255).astype(np.uint8)


def write_png(path: Path, rgba: np.ndarray) -> None:
    height, width = rgba.shape[:2]
    raw = b"".join(b"\x00" + rgba[row].tobytes() for row in range(height))

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    path.write_bytes(png)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [("icon-192.png", 192, {}), ("icon-512.png", 512, {}),
            ("icon-maskable-512.png", 512, {"maskable": True}),
            ("apple-touch-icon.png", 180, {"full_bleed": True})]
    for name, size, kw in jobs:
        write_png(OUT / name, render(size, **kw))
        print(f"{OUT / name}: {size} px, {(OUT / name).stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
