"""Draws the PNG icons (no image library needed), white ring on a rounded square: the customers' app teal, the staff's
blue, so nobody with both on the phone opens the wrong one."""

import struct
import sys
import zlib
from pathlib import Path


def png(size: int, colour: tuple[int, int, int], rounded: bool = True) -> bytes:
    rows = []
    r_corner = size * 0.22
    c = size / 2
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            px, py = x + 0.5, y + 0.5
            dx = max(r_corner - px, 0, px - (size - r_corner))
            dy = max(r_corner - py, 0, py - (size - r_corner))
            inside = dx * dx + dy * dy <= r_corner * r_corner
            d = ((px - c) ** 2 + (py - c * 1.02) ** 2) ** 0.5
            ring = size * 0.20 <= d <= size * 0.26
            dot = d <= size * 0.09
            if rounded and not inside:
                row += bytes([0, 0, 0, 0])
            elif ring or dot:
                row += bytes([255, 255, 255, 255])
            else:
                row += bytes([*colour, 255])
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b"")


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "web/public")
    for size in (192, 512):
        (out / f"app-icon-{size}.png").write_bytes(png(size, (15, 118, 110)))
        (out / f"staff-icon-{size}.png").write_bytes(png(size, (21, 93, 252), rounded=False))  # the phone rounds it itself
