"""Deterministic PNG images for the opt-in vision cases.

Every image is drawn here, so it carries no third-party content and its answer
is known by construction. The PNG stream is deflated by the small encoder below
(fixed Huffman codes, byte runs only) rather than by zlib, whose output differs
between zlib builds, so every machine produces the same bytes and dataset hash.
"""

import base64
import bisect
import struct
import zlib
from functools import cache

FIXTURE_PREFIX = "dpv-fixture:"

_COLORS = {
    "red": (220, 30, 30),
    "green": (30, 160, 50),
    "blue": (30, 70, 220),
}

# 5x7 glyphs drawn for this project. The set leaves out characters that are easy
# to confuse (0/O, 1/I, 2/Z, 5/S, 8/B).
_GLYPHS = {
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "7": ("#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
}
_CELL = 6  # pixels per glyph cell
_MARGIN = 2  # cells of white around the text


_LENGTH_BASE = (3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43)
_LENGTH_BASE += (51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258)
_LENGTH_EXTRA = (0,) * 8 + (1,) * 4 + (2,) * 4 + (3,) * 4 + (4,) * 4 + (5,) * 4 + (0,)


class _Bits:
    def __init__(self):
        self.out, self.acc, self.count = bytearray(), 0, 0

    def write(self, value: int, width: int):
        self.acc |= value << self.count
        self.count += width
        while self.count >= 8:
            self.out.append(self.acc & 0xFF)
            self.acc >>= 8
            self.count -= 8

    def code(self, code: int, width: int):
        # Huffman codes are packed most significant bit first.
        self.write(int(f"{code:0{width}b}"[::-1], 2), width)

    def symbol(self, value: int):
        if value < 144:
            self.code(0x30 + value, 8)
        elif value < 256:
            self.code(0x190 + value - 144, 9)
        elif value < 280:
            self.code(value - 256, 7)
        else:
            self.code(0xC0 + value - 280, 8)


def _zlib(data: bytes) -> bytes:
    """One fixed-Huffman deflate block that encodes byte runs as distance-1 copies."""
    bits = _Bits()
    bits.write(1, 1)  # final block
    bits.write(1, 2)  # fixed Huffman codes
    i = 0
    while i < len(data):
        window = data[i : i + 258]
        run = len(window) - len(window.lstrip(data[i - 1 : i])) if i else 0
        if run < 3:
            bits.symbol(data[i])
            i += 1
            continue
        index = bisect.bisect_right(_LENGTH_BASE, run) - 1
        bits.symbol(257 + index)
        bits.write(run - _LENGTH_BASE[index], _LENGTH_EXTRA[index])
        bits.code(0, 5)  # distance 1
        i += run
    bits.symbol(256)
    bits.write(0, 7)  # flush the last partial byte
    adler = struct.pack(">I", zlib.adler32(data))
    return b"\x78\x01" + bytes(bits.out) + adler


def _png(width: int, height: int, rows: list[bytes], rgb: bool) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data)
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", width, height, 8, 2 if rgb else 0, 0, 0, 0)
    raw = b"".join(b"\x00" + row for row in rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", _zlib(raw))
        + chunk(b"IEND", b"")
    )


def _solid(name: str) -> bytes:
    if name not in _COLORS:
        raise ValueError(f"Unknown vision fixture color: {name!r}")
    return _png(32, 32, [bytes(_COLORS[name]) * 32] * 32, rgb=True)


def _text(code: str) -> bytes:
    if not code or any(c not in _GLYPHS for c in code):
        raise ValueError(f"Vision fixture text has no glyph: {code!r}")
    cells = [""] * 7
    for index, char in enumerate(code):
        for y, line in enumerate(_GLYPHS[char]):
            cells[y] += ("." if index else "") + line
    pad = "." * _MARGIN
    cells = [pad + line + pad for line in cells]
    blank = "." * len(cells[0])
    cells = [blank] * _MARGIN + cells + [blank] * _MARGIN
    rows = [
        bytes(0 if cell == "#" else 255 for cell in line for _ in range(_CELL))
        for line in cells
        for _ in range(_CELL)
    ]
    return _png(len(rows[0]), len(rows), rows, rgb=False)


def _gray(size: str) -> bytes:
    width, _, height = size.partition("x")
    if not (width.isdigit() and height.isdigit()) or not (
        1 <= int(width) <= 4096 and 1 <= int(height) <= 4096
    ):
        raise ValueError(f"Gray vision fixture size must be WxH up to 4096: {size!r}")
    return _png(int(width), int(height), [b"\x80" * int(width)] * int(height), False)


@cache
def fixture_png(fixture: str) -> bytes:
    kind, _, value = fixture.partition(":")
    if kind == "solid":
        return _solid(value)
    if kind == "text":
        return _text(value)
    if kind == "gray":
        return _gray(value)
    raise ValueError(f"Unknown vision fixture: {fixture!r}")


@cache
def data_url(fixture: str) -> str:
    return "data:image/png;base64," + base64.b64encode(fixture_png(fixture)).decode()


def materialize(value):
    """Return a copy with every ``dpv-fixture:<id>`` string replaced by its data URL."""
    if isinstance(value, dict):
        return {key: materialize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [materialize(item) for item in value]
    if isinstance(value, str) and value.startswith(FIXTURE_PREFIX):
        return data_url(value.removeprefix(FIXTURE_PREFIX))
    return value
