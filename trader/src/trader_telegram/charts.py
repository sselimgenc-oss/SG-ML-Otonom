"""Saf Python stdlib hafif PNG grafik üreticisi (sıfır harici bağımlılık, düşük RAM).

2 GB RAM'li VM'de matplotlib/PIL gerektirmeden kümülatif R performans eğrisi PNG üretir.
"""
from __future__ import annotations

import struct
import zlib
from collections.abc import Sequence


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    chunk = chunk_type + data
    crc = zlib.crc32(chunk) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk + struct.pack(">I", crc)


def _draw_line(
    buf: bytearray,
    width: int,
    height: int,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    color: tuple[int, int, int],
) -> None:
    """Bresenham çizgi algoritması (kalınlık 2 px)."""
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    r, g, b = color
    while True:
        for ox in (0, 1):
            for oy in (0, 1):
                px, py = x0 + ox, y0 + oy
                if 0 <= px < width and 0 <= py < height:
                    idx = (py * width + px) * 3
                    buf[idx] = r
                    buf[idx + 1] = g
                    buf[idx + 2] = b
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def render_cumulative_r_png(
    r_values: Sequence[float],
    *,
    width: int = 480,
    height: int = 240,
) -> bytes | None:
    """Kapanan işlemlerin R serisinden kümülatif R eğrisi PNG baytları üretir.

    En az 2 işlem gerekir; yetersiz veride None döner.
    """
    vals = [float(x) for x in r_values]
    if len(vals) < 2:
        return None

    cum: list[float] = [0.0]
    acc = 0.0
    for v in vals:
        acc += v
        cum.append(acc)

    # Koyu temiz arka plan (#121826)
    bg = (18, 24, 38)
    buf = bytearray(width * height * 3)
    for i in range(0, len(buf), 3):
        buf[i] = bg[0]
        buf[i + 1] = bg[1]
        buf[i + 2] = bg[2]

    pad_x, pad_y = 28, 24
    plot_w = width - 2 * pad_x
    plot_h = height - 2 * pad_y

    lo = min(cum)
    hi = max(cum)
    span = max(hi - lo, 0.5)

    def to_xy(idx: int, val: float) -> tuple[int, int]:
        x = pad_x + int(round(idx / (len(cum) - 1) * plot_w))
        y = pad_y + int(round((hi - val) / span * plot_h))
        return x, y

    # 0.0 R referans çizgisi (gri)
    _, y_zero = to_xy(0, 0.0)
    if pad_y <= y_zero <= height - pad_y:
        _draw_line(buf, width, height, pad_x, y_zero, width - pad_x, y_zero, (85, 98, 120))

    # Eğri rengi: pozitif yeşil, negatif kırmızı
    line_color = (46, 204, 113) if cum[-1] >= 0.0 else (231, 76, 60)
    for i in range(len(cum) - 1):
        x0, y0 = to_xy(i, cum[i])
        x1, y1 = to_xy(i + 1, cum[i + 1])
        _draw_line(buf, width, height, x0, y0, x1, y1, line_color)

    # PNG scanlines (filter byte 0)
    raw = bytearray()
    stride = width * 3
    for row in range(height):
        raw.append(0)
        start = row * stride
        raw.extend(buf[start : start + stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), level=6))
        + _png_chunk(b"IEND", b"")
    )
