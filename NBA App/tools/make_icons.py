"""Draw the Hoops Desk app icon (a basketball on black) as PNGs. Standard library only.

python tools/make_icons.py   -> static/icon-180.png, icon-192.png, icon-512.png
"""
import math
import struct
import zlib
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "static"
BG = (18, 18, 17)
BALL = (232, 104, 42)
SEAM = (24, 20, 18)


def color_at(x, y):
    """x, y in 0..1. Returns an RGB tuple."""
    cx = cy = 0.5
    r = 0.36
    dx, dy = x - cx, y - cy
    d = math.hypot(dx, dy)
    if d > r:
        return BG
    w = 0.018  # seam half-width
    seams = (
        abs(dx) < w,                                   # vertical seam
        abs(dy) < w,                                   # horizontal seam
        abs(math.hypot(x - (cx - 0.47), dy) - 0.40) < w,  # left curve
        abs(math.hypot(x - (cx + 0.47), dy) - 0.40) < w,  # right curve
        d > r - 0.012,                                 # outline
    )
    if any(seams):
        return SEAM
    shade = 1 - 0.22 * max(0, (dx + dy) / r)            # light from top left
    return tuple(min(255, int(c * shade)) for c in BALL)


def render(size, ss=3):
    rows = []
    for py in range(size):
        row = bytearray([0])  # filter type 0
        for px in range(size):
            acc = [0, 0, 0]
            for sy in range(ss):
                for sx in range(ss):
                    c = color_at((px + (sx + 0.5) / ss) / size, (py + (sy + 0.5) / ss) / size)
                    acc[0] += c[0]; acc[1] += c[1]; acc[2] += c[2]
            row += bytes(v // (ss * ss) for v in acc)
        rows.append(bytes(row))
    return b"".join(rows)


def png(size, raw):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)  # 8-bit RGB
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


if __name__ == "__main__":
    for size in (180, 192, 512):
        out = STATIC / f"icon-{size}.png"
        out.write_bytes(png(size, render(size, 3 if size < 300 else 2)))
        print("wrote", out.name)
