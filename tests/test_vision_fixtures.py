"""Generated PNG fixtures decode to the drawn pixels and never change by accident."""

import base64
import hashlib
import struct
import zlib

import pytest

from deepseek_provider_verifier.vision_fixtures import (
    FIXTURE_PREFIX,
    _zlib,
    data_url,
    fixture_png,
    materialize,
)


def decode(png: bytes) -> tuple[int, int, int, list[bytes]]:
    """Return width, height, channels and unfiltered rows, checking every CRC."""
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    offset, chunks = 8, []
    while offset < len(png):
        (length,) = struct.unpack(">I", png[offset : offset + 4])
        kind = png[offset + 4 : offset + 8]
        data = png[offset + 8 : offset + 8 + length]
        (crc,) = struct.unpack(">I", png[offset + 8 + length : offset + 12 + length])
        assert crc == zlib.crc32(kind + data)
        chunks.append((kind, data))
        offset += 12 + length
    assert [k for k, _ in chunks] == [b"IHDR", b"IDAT", b"IEND"]
    width, height, depth, color, *_ = struct.unpack(">IIBBBBB", chunks[0][1])
    assert depth == 8 and color in (0, 2)
    channels = 3 if color == 2 else 1
    raw = zlib.decompress(chunks[1][1])
    stride = 1 + width * channels
    assert len(raw) == stride * height
    rows = [raw[i * stride : (i + 1) * stride] for i in range(height)]
    assert all(row[0] == 0 for row in rows)
    return width, height, channels, [row[1:] for row in rows]


@pytest.mark.parametrize(
    ("fixture", "rgb"),
    [
        ("solid:red", (220, 30, 30)),
        ("solid:green", (30, 160, 50)),
        ("solid:blue", (30, 70, 220)),
    ],
)
def test_solid_fixtures_are_one_color(fixture, rgb):
    width, height, channels, rows = decode(fixture_png(fixture))
    assert channels == 3 and width == height == 32
    assert all(row == bytes(rgb) * width for row in rows)


def test_text_fixture_draws_dark_glyphs_on_white():
    width, height, channels, rows = decode(fixture_png("text:7KX4"))
    assert channels == 1 and height == 66 and width == 162
    pixels = b"".join(rows)
    assert set(pixels) == {0, 255}
    # Four glyphs of 5x7 cells, 6 px each, separated by blank columns.
    ink = [x for x in range(width) if any(row[x] == 0 for row in rows)]
    assert ink[0] == 12 and ink[-1] == width - 13
    for gap in (42, 78, 114):
        assert all(rows[y][gap + i] == 255 for y in range(height) for i in range(6))


@pytest.mark.parametrize("size", [64, 256, 1024, 1400, 2000])
def test_gray_fixtures_have_the_stated_size(size):
    width, height, channels, rows = decode(fixture_png(f"gray:{size}x{size}"))
    assert (width, height, channels) == (size, size, 1)
    assert all(row == b"\x80" * size for row in rows)


def test_encoder_round_trips_runs_and_literals():
    data = bytes(range(256)) * 3 + b"\x00" * 1000 + b"ab" * 300 + b"\xff" * 259
    assert zlib.decompress(_zlib(data)) == data
    assert zlib.decompress(_zlib(b"")) == b""


def test_unknown_fixtures_and_glyphs_are_rejected():
    for fixture in (
        "solid:purple",
        "text:0O",
        "text:",
        "photo:cat",
        "gray:0x10",
        "gray:5000x10",
        "gray:10",
    ):
        with pytest.raises(ValueError):
            fixture_png(fixture)


def test_fixture_bytes_are_pinned_and_small():
    # Bytes come from DPV's own deflate encoder, so every build matches.
    digests = {
        "solid:red": "e1dc1fc06ceef15bf0f395ce9da98fe7dd3d22508fbdb3d7ff4909711cdb83cc",
        "solid:green": "d1c1205f4fcb029f7e9c88c8cde135e7cf40e0118267773a044fc0498d28d4cb",
        "solid:blue": "46c33d379e2298604a0e8a11b116304913bd6c4eae7b2b16228a739c3ae1ca18",
        "text:7KX4": "417ea5e63743772943113842216ce8c248b54c33732a34a14f2aa7a67a048cb1",
        "text:X47K": "9f0ba8e978489f79bb17042f4c8655707e9a9f3f60d5010d1c56e17101789917",
        "gray:64x64": "c86d033f3c184030e58df4566ebcc1ea3670d22a46849ddfbe214242cc092fed",
        "gray:256x256": "f4c36f25f2cd3c2f2f645ddc74a95bc45cebdb0519634b8c63f61696e53d81a5",
        "gray:1024x1024": "7e9bde521484a932928b7b2e4b7a7f90d8778083e1ac8f9575fa69d4f74678bf",
        "gray:1400x1400": "b456bf52d9cdfd5f9cf6aa9271764c844f7813b8bd9c7d564e9c9f400c68df94",
        "gray:2000x2000": "a40f39732220de37696e7d297dcc0588870311a3ce263b16d4fb2497631ea787",
    }
    for fixture, digest in digests.items():
        url = data_url(fixture)
        assert url.startswith("data:image/png;base64,")
        assert len(url) < 64 * 1024
        assert base64.b64decode(url.split(",", 1)[1]) == fixture_png(fixture)
        assert hashlib.sha256(fixture_png(fixture)).hexdigest() == digest


def test_materialize_replaces_only_fixture_urls():
    step = {
        "kind": "user",
        "content": [
            {"type": "input_text", "text": f"Not a URL: {FIXTURE_PREFIX}solid:red"},
            {"type": "input_image", "image_url": f"{FIXTURE_PREFIX}solid:red"},
        ],
        "request": {
            "messages": [
                {
                    "role": "assistant",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": f"{FIXTURE_PREFIX}text:7KX4"},
                        }
                    ],
                }
            ]
        },
    }
    out = materialize(step)
    assert out["content"][0] == step["content"][0]
    assert out["content"][1]["image_url"] == data_url("solid:red")
    nested = out["request"]["messages"][0]["content"][0]["image_url"]["url"]
    assert nested == data_url("text:7KX4")
    assert step["content"][1]["image_url"] == f"{FIXTURE_PREFIX}solid:red"
    with pytest.raises(ValueError):
        materialize({"image_url": f"{FIXTURE_PREFIX}solid:red "})
