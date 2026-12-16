"""SG-ML-Otonom Telegram Kontrol Merkezi koyu lacivert/turkuaz PNG kart üreticisi.

Görsel sistem (SG-ML-Telegram tasarım dili, 960 px genişlik):
- Arka plan geçişi: #103648 -> #0F2136
- İkincil yüzey:    #1A2C3D, kenarlık #345364
- Turkuaz vurgu:    #64E0CD / #87ECDB
- Pozitif / Negatif / Uyarı: #34D399 / #FFA89F / #EFBC69
- Metin:            #F3F8FF (ana) / #B6CBDD (ikincil)

Pillow (PIL) ile ~20–40 ms içinde yüksek çözünürlüklü PNG üretir;
Pillow kurulu değilse saf Python stdlib yedek üreticiye sessizce düşer.
"""
from __future__ import annotations

import io
import math
import re
import struct
import zlib
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

# Koyu lacivert / turkuaz görsel sistem renkleri
BG_TOP = (16, 54, 72)          # #103648
BG_BOTTOM = (15, 33, 54)       # #0F2136
BG_CARD = (26, 44, 61)         # #1A2C3D
BG_TILE = (24, 52, 72)         # #183448 (yarı şeffaf cam kutu etkisi)
BORDER = (52, 83, 100)         # #345364
GRID_LINE = (38, 62, 84)       # #263E54
ZERO_LINE = (84, 114, 140)     # #54728C
BAR_TRACK = (64, 88, 117)      # #405875
TEXT_MAIN = (243, 248, 255)    # #F3F8FF
TEXT_MUTED = (182, 203, 221)   # #B6CBDD
ACCENT_TEAL = (100, 224, 205)  # #64E0CD
BRAND_TEAL = (135, 236, 219)   # #87ECDB
PROFIT_GREEN = (52, 211, 153)  # #34D399
LOSS_CORAL = (255, 168, 159)   # #FFA89F
WARN_AMBER = (239, 188, 105)   # #EFBC69

try:
    from PIL import Image, ImageDraw, ImageFont  # type: ignore[import-not-found]
    _HAS_PIL = True
except Exception:  # noqa: BLE001
    _HAS_PIL = False

_FONT_REGULAR_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
)
_FONT_BOLD_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
)
_FONT_MONO_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoMono-Regular.ttf",
)
_FONT_CACHE: dict[tuple[str, int], Any] = {}
_BANNER_CACHE: dict[tuple[str, str], bytes] = {}


def _load_font(kind: str, size: int) -> Any:
    key = (kind, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    candidates = {
        "regular": _FONT_REGULAR_CANDIDATES,
        "bold": _FONT_BOLD_CANDIDATES,
        "mono": _FONT_MONO_CANDIDATES,
    }.get(kind, _FONT_REGULAR_CANDIDATES)
    font = None
    for path in candidates:
        if Path(path).is_file():
            try:
                font = ImageFont.truetype(path, size=size)
                break
            except OSError:
                continue
    if font is None:
        try:
            font = ImageFont.load_default(size=size)
        except TypeError:
            font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def _fmt_tr_num(val: float, dec: int = 2, signed: bool = False) -> str:
    sign = ""
    if signed:
        if val > 0:
            sign = "+"
        elif val < 0:
            sign = "−"
    elif val < 0:
        sign = "−"
    s = f"{abs(val):,.{dec}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{sign}{s}"


def _png_bytes(img: Any) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=False, compress_level=3)
    return buf.getvalue()


def _make_gradient_canvas(width: int, height: int) -> Any:
    """#103648 -> #0F2136 yumuşak koyu lacivert geçişli tuval üretir."""
    img = Image.new("RGB", (width, height), BG_BOTTOM)
    draw = ImageDraw.Draw(img)
    r0, g0, b0 = BG_TOP
    r1, g1, b1 = BG_BOTTOM
    denom = max(1, height - 1)
    for y in range(height):
        t = min(1.0, (y / denom) * 1.15)
        r = int(r0 + (r1 - r0) * t)
        g = int(g0 + (g1 - g0) * t)
        b = int(b0 + (b1 - b0) * t)
        draw.line((0, y, width, y), fill=(r, g, b))
    return img


def _draw_brand_bar(draw: Any, width: int, title: str, mode_badge: str = "SANAL İŞLEM") -> None:
    f_title = _load_font("bold", 34)
    f_badge = _load_font("bold", 20)
    draw.text((40, 26), title, fill=BRAND_TEAL, font=f_title)
    bb = draw.textbbox((0, 0), mode_badge, font=f_badge)
    bw = bb[2] - bb[0]
    draw.text((width - 40 - bw, 34), mode_badge, fill=TEXT_MUTED, font=f_badge)


# ---------------------------------------------------------------------------
# Saf Python stdlib yedek PNG üreticisi (Pillow yoksa devreye girer)
# ---------------------------------------------------------------------------
def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    chunk = chunk_type + data
    crc = zlib.crc32(chunk) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk + struct.pack(">I", crc)


def _draw_line_raw(
    buf: bytearray,
    width: int,
    height: int,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    color: tuple[int, int, int],
) -> None:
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


def _render_cumulative_r_stdlib(
    r_values: Sequence[float],
    *,
    width: int = 480,
    height: int = 240,
) -> bytes | None:
    vals = [float(x) for x in r_values]
    if len(vals) < 2:
        return None
    cum: list[float] = [0.0]
    acc = 0.0
    for v in vals:
        acc += v
        cum.append(acc)

    buf = bytearray(width * height * 3)
    for i in range(0, len(buf), 3):
        buf[i] = BG_BOTTOM[0]
        buf[i + 1] = BG_BOTTOM[1]
        buf[i + 2] = BG_BOTTOM[2]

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

    _, y_zero = to_xy(0, 0.0)
    if pad_y <= y_zero <= height - pad_y:
        _draw_line_raw(buf, width, height, pad_x, y_zero, width - pad_x, y_zero, ZERO_LINE)

    line_color = PROFIT_GREEN if cum[-1] >= 0.0 else LOSS_CORAL
    for i in range(len(cum) - 1):
        x0, y0 = to_xy(i, cum[i])
        x1, y1 = to_xy(i + 1, cum[i + 1])
        _draw_line_raw(buf, width, height, x0, y0, x1, y1, line_color)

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


def _draw_curve_panel(
    img: Any,
    plot_box: tuple[int, int, int, int],
    r_values: Sequence[float],
) -> None:
    x0, y0, x1, y1 = plot_box
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(plot_box, radius=16, fill=BG_CARD, outline=BORDER, width=1)

    vals = [float(v) for v in r_values]
    if len(vals) < 2:
        return

    cum: list[float] = [0.0]
    acc = 0.0
    for v in vals:
        acc += v
        cum.append(acc)

    pad_l, pad_r, pad_t, pad_b = 76, 28, 20, 30
    px0, py0, px1, py1 = x0 + pad_l, y0 + pad_t, x1 - pad_r, y1 - pad_b
    pw = max(1, px1 - px0)
    ph = max(1, py1 - py0)

    lo = min(min(cum), 0.0)
    hi = max(max(cum), 0.0)
    margin = max((hi - lo) * 0.14, 0.4)
    lo -= margin
    hi += margin
    span = max(hi - lo, 0.5)

    def to_xy(idx: int, val: float) -> tuple[float, float]:
        x = px0 + (idx / (len(cum) - 1)) * pw
        y = py0 + ((hi - val) / span) * ph
        return x, y

    f_axis = _load_font("regular", 15)
    for step in range(4):
        val = lo + (hi - lo) * (step / 3.0)
        _, gy = to_xy(0, val)
        draw.line((px0, gy, px1, gy), fill=GRID_LINE, width=1)
        lbl = f"{_fmt_tr_num(val, 1, signed=True)}R"
        bb = draw.textbbox((0, 0), lbl, font=f_axis)
        draw.text((px0 - 12 - (bb[2] - bb[0]), gy - 8), lbl, fill=TEXT_MUTED, font=f_axis)

    _, y_zero = to_xy(0, 0.0)
    if py0 <= y_zero <= py1:
        draw.line((px0, y_zero, px1, y_zero), fill=ZERO_LINE, width=2)

    pts = [to_xy(i, v) for i, v in enumerate(cum)]
    line_col = PROFIT_GREEN if cum[-1] >= 0.0 else LOSS_CORAL

    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    base_y = min(max(y_zero, py0), py1)
    poly = [(pts[0][0], base_y)] + pts + [(pts[-1][0], base_y)]
    odraw.polygon(poly, fill=(line_col[0], line_col[1], line_col[2], 38))
    img.paste(Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB"))

    draw = ImageDraw.Draw(img)
    for i in range(len(pts) - 1):
        draw.line((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]), fill=line_col, width=4)

    lx, ly = pts[-1]
    draw.ellipse((lx - 6, ly - 6, lx + 6, ly + 6), fill=line_col, outline=TEXT_MAIN, width=2)

    n_trades = len(vals)
    draw.text((px0, py1 + 6), "0", fill=TEXT_MUTED, font=f_axis)
    end_lbl = f"#{n_trades} işlem"
    bb = draw.textbbox((0, 0), end_lbl, font=f_axis)
    draw.text((px1 - (bb[2] - bb[0]), py1 + 6), end_lbl, fill=TEXT_MUTED, font=f_axis)


# ---------------------------------------------------------------------------
# 1) İnce Başlık Şeridi (960x92, önbellekli) — Liste ve Ayar Ekranları
# ---------------------------------------------------------------------------
def render_header_banner_png(
    title: str,
    *,
    mode_badge: str = "SANAL İŞLEM",
    width: int = 960,
    height: int = 92,
) -> bytes | None:
    """Tüm metin/liste ekranları için 960x92 koyu lacivert/turkuaz başlık bandı."""
    if not _HAS_PIL:
        return None
    cache_key = (title, mode_badge)
    if cache_key in _BANNER_CACHE:
        return _BANNER_CACHE[cache_key]

    img = _make_gradient_canvas(width, height)
    draw = ImageDraw.Draw(img)
    _draw_brand_bar(draw, width, title[:28], mode_badge[:18])
    draw.line((0, height - 2, width, height - 2), fill=BORDER, width=2)
    png = _png_bytes(img)
    if len(_BANNER_CACHE) < 128:
        _BANNER_CACHE[cache_key] = png
    return png


# ---------------------------------------------------------------------------
# 2) Özet (Ana Menü) Kartı — 960x410
# ---------------------------------------------------------------------------
def render_home_card_png(
    *,
    signals_count: int,
    open_count: int,
    closed_count: int,
    net_r: float | None,
    mode_badge: str = "SANAL İŞLEM",
    period_label: str = "Tüm dönem",
    width: int = 960,
    height: int = 410,
) -> bytes | None:
    """SG-ML-Telegram Özet ekranı kartı: 2 eşit sayaç kutusu + dev Net R."""
    if not _HAS_PIL:
        return None

    img = _make_gradient_canvas(width, height)
    draw = ImageDraw.Draw(img)
    _draw_brand_bar(draw, width, "SG-ML-Otonom", mode_badge)

    # İki eşit cam kutu (Yeni sinyal | Açık pozisyon)
    gap = 20
    box_w = (width - 80 - gap) // 2
    by0, by1 = 96, 224
    f_lbl = _load_font("regular", 26)
    f_num = _load_font("bold", 56)

    for idx, (lbl, val) in enumerate((("Yeni sinyal", str(signals_count)), ("Açık pozisyon", str(open_count)))):
        bx0 = 40 + idx * (box_w + gap)
        draw.rounded_rectangle((bx0, by0, bx0 + box_w, by1), radius=18, fill=BG_TILE, outline=BORDER, width=1)
        draw.text((bx0 + 24, by0 + 18), lbl, fill=TEXT_MUTED, font=f_lbl)
        draw.text((bx0 + 24, by0 + 54), val, fill=TEXT_MAIN, font=f_num)

    # Kapanış özeti + dev Net R
    f_sub = _load_font("regular", 24)
    f_hero = _load_font("bold", 82)
    draw.text((40, 252), f"{closed_count} kapanış · {period_label}", fill=TEXT_MUTED, font=f_sub)

    if isinstance(net_r, (int, float)) and closed_count > 0:
        hero_txt = f"{_fmt_tr_num(float(net_r), 2, signed=True)} R"
        hero_col = PROFIT_GREEN if net_r > 0 else (LOSS_CORAL if net_r < 0 else TEXT_MAIN)
    else:
        hero_txt = "Veri yok"
        hero_col = TEXT_MUTED
    draw.text((40, 290), hero_txt, fill=hero_col, font=f_hero)
    draw.line((0, height - 2, width, height - 2), fill=BORDER, width=2)
    return _png_bytes(img)


# ---------------------------------------------------------------------------
# 3) Performans Kartı — Hero Net R + Başarı Çubuğu + Gerçek Kümülatif R Eğrisi
# ---------------------------------------------------------------------------
def render_performance_card_png(
    *,
    period_label: str,
    perf_data: Mapping[str, Any] | None,
    r_values: Sequence[float],
    mode_badge: str = "SANAL İŞLEM",
    width: int = 960,
) -> bytes | None:
    """SG-ML-Telegram Performans kartı: Dev Net R + Başarı çubuğu + R eğrisi."""
    if not _HAS_PIL:
        return _render_cumulative_r_stdlib(r_values) if len(r_values) >= 2 else None

    vals = [float(v) for v in r_values]
    has_curve = len(vals) >= 2
    height = 560 if has_curve else 340

    img = _make_gradient_canvas(width, height)
    draw = ImageDraw.Draw(img)
    _draw_brand_bar(draw, width, "Performans", mode_badge)

    n = int((perf_data or {}).get("n", 0) or 0)
    tot_r = (perf_data or {}).get("total_r")
    wr = (perf_data or {}).get("win_rate")

    f_sub = _load_font("regular", 24)
    f_hero = _load_font("bold", 80)
    draw.text((40, 92), f"{period_label} · {n} kapanış", fill=TEXT_MUTED, font=f_sub)

    if isinstance(tot_r, (int, float)) and n > 0:
        hero_txt = f"{_fmt_tr_num(float(tot_r), 2, signed=True)} R"
        hero_col = PROFIT_GREEN if tot_r > 0 else (LOSS_CORAL if tot_r < 0 else TEXT_MAIN)
    else:
        hero_txt = "Veri yok"
        hero_col = TEXT_MUTED
    draw.text((40, 128), hero_txt, fill=hero_col, font=f_hero)

    # Başarı oranı çubuğu (yalnız doğrulanmış veri varsa)
    bar_y0, bar_y1 = 232, 248
    draw.rounded_rectangle((40, bar_y0, width - 40, bar_y1), radius=8, fill=BAR_TRACK)
    if isinstance(wr, (int, float)) and n > 0:
        pct = max(0.0, min(100.0, float(wr)))
        if pct > 0:
            fw = max(16, int((width - 80) * (pct / 100.0)))
            draw.rounded_rectangle((40, bar_y0, 40 + fw, bar_y1), radius=8, fill=ACCENT_TEAL)
        wins = sum(1 for v in vals if v > 0) if len(vals) == n else None
        win_part = f"{wins} kazanç · " if wins is not None else ""
        draw.text((40, 264), f"{win_part}%{_fmt_tr_num(pct, 1)} başarı", fill=TEXT_MAIN, font=f_sub)
    else:
        draw.text((40, 264), "Bu dönem için kapanan işlem verisi yok", fill=TEXT_MUTED, font=f_sub)

    if has_curve:
        _draw_curve_panel(img, (40, 312, width - 40, height - 26), vals)

    draw = ImageDraw.Draw(img)
    draw.line((0, height - 2, width, height - 2), fill=BORDER, width=2)
    return _png_bytes(img)


# ---------------------------------------------------------------------------
# 4) Tekil Strateji Kartı (32 stratejiden herhangi biri)
# ---------------------------------------------------------------------------
def render_strategy_card_png(
    tier_name: str,
    sid: str,
    det: Mapping[str, Any],
    *,
    mode_badge: str = "SANAL İŞLEM",
    width: int = 960,
) -> bytes | None:
    """Tekil strateji için koyu lacivert/turkuaz özet + R eğrisi kartı."""
    closed_list = list(det.get("closed_trades") or [])
    r_vals: list[float] = []
    for t in reversed(closed_list):
        rv = t.get("net_r") if t.get("net_r") is not None else t.get("r_multiple")
        if isinstance(rv, (int, float)):
            r_vals.append(float(rv))

    if not _HAS_PIL:
        return _render_cumulative_r_stdlib(r_vals) if len(r_vals) >= 2 else None

    has_curve = len(r_vals) >= 2
    height = 510 if has_curve else 300
    img = _make_gradient_canvas(width, height)
    draw = ImageDraw.Draw(img)
    _draw_brand_bar(draw, width, f"{sid} · {tier_name}", mode_badge)

    op_cnt = int(det.get("open", 0) or 0)
    cl_cnt = int(det.get("closed", 0) or 0)
    wr = det.get("win_rate")
    net_r = det.get("net_r")

    gap = 20
    box_w = (width - 80 - gap) // 2
    by0, by1 = 92, 186
    f_lbl = _load_font("regular", 22)
    f_num = _load_font("bold", 42)
    wr_txt = f"%{wr:.1f}" if isinstance(wr, (int, float)) and cl_cnt > 0 else "—"
    for idx, (lbl, val) in enumerate((("Açık / Kapanış", f"{op_cnt} / {cl_cnt}"), ("Başarı oranı", wr_txt))):
        bx0 = 40 + idx * (box_w + gap)
        draw.rounded_rectangle((bx0, by0, bx0 + box_w, by1), radius=16, fill=BG_TILE, outline=BORDER, width=1)
        draw.text((bx0 + 22, by0 + 12), lbl, fill=TEXT_MUTED, font=f_lbl)
        draw.text((bx0 + 22, by0 + 42), val, fill=TEXT_MAIN, font=f_num)

    f_hero = _load_font("bold", 64)
    if isinstance(net_r, (int, float)) and (op_cnt or cl_cnt):
        hero_txt = f"{_fmt_tr_num(float(net_r), 2, signed=True)} R"
        hero_col = PROFIT_GREEN if net_r > 0 else (LOSS_CORAL if net_r < 0 else TEXT_MAIN)
    else:
        hero_txt = "0,00 R"
        hero_col = TEXT_MUTED
    draw.text((40, 204), hero_txt, fill=hero_col, font=f_hero)

    if has_curve:
        _draw_curve_panel(img, (40, 286, width - 40, height - 24), r_vals)

    draw = ImageDraw.Draw(img)
    draw.line((0, height - 2, width, height - 2), fill=BORDER, width=2)
    return _png_bytes(img)


# ---------------------------------------------------------------------------
# 5) Geriye dönük uyumlu kartlar (Performans eğrisi, ML1, Piyasalar)
# ---------------------------------------------------------------------------
def render_cumulative_r_png(
    r_values: Sequence[float],
    *,
    width: int = 960,
    height: int = 540,
    title: str = "Kümülatif R Performans Eğrisi",
    subtitle: str | None = None,
    stats: Mapping[str, Any] | None = None,
) -> bytes | None:
    """En az 2 kapanan işlemle kümülatif R PNG kartı üretir."""
    vals = [float(x) for x in r_values]
    if len(vals) < 2:
        return None
    if not _HAS_PIL:
        return _render_cumulative_r_stdlib(vals, width=min(width, 480), height=min(height, 240))

    perf = dict(stats or {})
    if "n" not in perf:
        perf["n"] = len(vals)
    if "total_r" not in perf:
        perf["total_r"] = sum(vals)
    if "win_rate" not in perf:
        perf["win_rate"] = (sum(1 for v in vals if v > 0) / len(vals)) * 100.0
    return render_performance_card_png(
        period_label=subtitle or "Tüm dönem",
        perf_data=perf,
        r_values=vals,
        width=width,
    )


def render_ml1_card_png(
    ml1_summary: Mapping[str, Any],
    *,
    width: int = 960,
    height: int = 480,
) -> bytes | None:
    """Yapay Zekâ (ML1) koyu lacivert/turkuaz görsel kartı."""
    if not _HAS_PIL:
        return None
    img = _make_gradient_canvas(width, height)
    draw = ImageDraw.Draw(img)
    _draw_brand_bar(draw, width, "ML1 · Model puanı", "SANAL İŞLEM")

    status = str(ml1_summary.get("status") or "Veri yok")
    samples = str(ml1_summary.get("train_samples") or "Veri yok")
    calib = str(ml1_summary.get("calibration") or "Veri yok")

    f_lbl = _load_font("regular", 20)
    f_val = _load_font("bold", 26)
    gap = 18
    bw = (width - 80 - 2 * gap) // 3
    cards = [
        ("Durum", status[:18], PROFIT_GREEN if "Aktif" in status else WARN_AMBER),
        ("Eğitim örneği", samples, TEXT_MAIN),
        ("Kalibrasyon", calib[:18], PROFIT_GREEN if "Geçti" in calib else (LOSS_CORAL if "Geçmedi" in calib else TEXT_MUTED)),
    ]
    for idx, (lbl, val, col) in enumerate(cards):
        bx0 = 40 + idx * (bw + gap)
        draw.rounded_rectangle((bx0, 96, bx0 + bw, 188), radius=16, fill=BG_TILE, outline=BORDER, width=1)
        draw.text((bx0 + 18, 110), lbl, fill=TEXT_MUTED, font=f_lbl)
        draw.text((bx0 + 18, 142), val, fill=col, font=f_val)

    draw.rounded_rectangle((40, 210, width - 40, height - 56), radius=16, fill=BG_CARD, outline=BORDER, width=1)
    f_sec = _load_font("bold", 22)
    f_row = _load_font("mono", 18)
    f_sub = _load_font("regular", 17)
    draw.text((62, 226), "Puan Aralığına Göre Gerçekleşen Sonuç", fill=TEXT_MAIN, font=f_sec)

    buckets = list(ml1_summary.get("buckets") or [])
    if not buckets:
        buckets = ["0,60+: Veri yok (n=0)", "0,50–0,60: Veri yok (n=0)", "< 0,50: Veri yok (n=0)"]

    y_cur = 272
    bar_x0 = 216
    bar_w = 340
    for b_line in buckets[:3]:
        parts = str(b_line).split(":", 1)
        lbl = parts[0].strip()
        rest = parts[1].strip() if len(parts) > 1 else ""
        m_pct = re.search(r"%(\d+(?:\.\d+)?)", rest)
        pct = float(m_pct.group(1)) if m_pct else 0.0
        draw.text((62, y_cur + 4), lbl, fill=TEXT_MAIN, font=f_row)
        draw.rounded_rectangle((bar_x0, y_cur + 4, bar_x0 + bar_w, y_cur + 28), radius=8, fill=BAR_TRACK)
        if m_pct and pct > 0:
            fw = max(14, int(bar_w * min(pct, 100.0) / 100.0))
            col = PROFIT_GREEN if pct >= 50 else (WARN_AMBER if pct >= 35 else LOSS_CORAL)
            draw.rounded_rectangle((bar_x0, y_cur + 4, bar_x0 + fw, y_cur + 28), radius=8, fill=col)
        draw.text((bar_x0 + bar_w + 18, y_cur + 4), rest[:30], fill=TEXT_MUTED, font=f_sub)
        y_cur += 48

    f_foot = _load_font("regular", 15)
    draw.text((40, height - 36), "Not: ML1 skoru sıralama puanıdır; kazanma olasılığı değildir.", fill=TEXT_MUTED, font=f_foot)
    draw.line((0, height - 2, width, height - 2), fill=BORDER, width=2)
    return _png_bytes(img)


def render_markets_card_png(
    market_targets: Mapping[str, int],
    market_connected: Mapping[str, bool],
    market_notes: Mapping[str, str],
    risk_pct_by_market: Mapping[str, float],
    *,
    last_scan_str: str = "",
    width: int = 960,
    height: int = 470,
) -> bytes | None:
    """4 piyasanın veri sağlığı ve güncellik durumu için koyu lacivert/turkuaz kart."""
    if not _HAS_PIL:
        return None
    img = _make_gradient_canvas(width, height)
    draw = ImageDraw.Draw(img)
    _draw_brand_bar(draw, width, "Piyasalar ve Veri Sağlığı", "4 PİYASA")

    titles = [
        ("crypto", "Kripto (4H)", "Binance / OKX"),
        ("us", "ABD (1D)", "NASDAQ / NYSE"),
        ("bist", "BIST (1D)", "TRY + USD Çift Kur"),
        ("commodity", "Emtia (1D)", "Altın / Gümüş / Enerji"),
    ]
    gap = 20
    cw = (width - 80 - gap) // 2
    ch = 160
    f_name = _load_font("bold", 24)
    f_sub = _load_font("regular", 16)
    f_stat = _load_font("bold", 16)
    f_mono = _load_font("mono", 18)

    for idx, (key, label, desc) in enumerate(titles):
        col = idx % 2
        row = idx // 2
        x0 = 40 + col * (cw + gap)
        y0 = 100 + row * (ch + gap)
        x1, y1 = x0 + cw, y0 + ch

        connected = bool(market_connected.get(key))
        target = int(market_targets.get(key, 0) or 0)
        note = str(market_notes.get(key) or "")
        risk_pct = float(risk_pct_by_market.get(key, 0.01) or 0.01) * 100.0

        m_ratio = re.search(r"(\d+)\s*/\s*(\d+)", note)
        fresh_n = int(m_ratio.group(1)) if m_ratio else (target if connected else 0)
        total_n = int(m_ratio.group(2)) if m_ratio else max(target, 1)
        ratio = min(1.0, fresh_n / max(total_n, 1))

        draw.rounded_rectangle((x0, y0, x1, y1), radius=16, fill=BG_CARD, outline=BORDER, width=1)
        draw.text((x0 + 20, y0 + 16), label, fill=TEXT_MAIN, font=f_name)
        draw.text((x0 + 20, y0 + 46), f"{desc} · Risk %{_fmt_tr_num(risk_pct, 1)}", fill=TEXT_MUTED, font=f_sub)

        pill_txt = "EKSİK" if (connected and fresh_n < total_n) else ("GÜNCEL" if connected else "KAPALI")
        pill_col = WARN_AMBER if (connected and fresh_n < total_n) else (PROFIT_GREEN if connected else LOSS_CORAL)
        bb = draw.textbbox((0, 0), pill_txt, font=f_stat)
        pw = (bb[2] - bb[0]) + 20
        draw.rounded_rectangle((x1 - 20 - pw, y0 + 16, x1 - 20, y0 + 44), radius=12, fill=BG_TILE, outline=pill_col, width=1)
        draw.text((x1 - 10 - pw, y0 + 21), pill_txt, fill=pill_col, font=f_stat)

        bx0, by0, bx1, by1 = x0 + 20, y0 + 82, x1 - 20, y0 + 98
        draw.rounded_rectangle((bx0, by0, bx1, by1), radius=8, fill=BAR_TRACK)
        if ratio > 0:
            fw = max(14, int((bx1 - bx0) * ratio))
            bar_col = ACCENT_TEAL if ratio >= 0.99 else (WARN_AMBER if ratio >= 0.7 else LOSS_CORAL)
            draw.rounded_rectangle((bx0, by0, bx0 + fw, by1), radius=8, fill=bar_col)

        draw.text((x0 + 20, y0 + 110), f"{fresh_n}/{total_n} güncel", fill=TEXT_MAIN, font=f_mono)
        short_note = note.split("·")[-1].strip() if "·" in note else note
        draw.text((x0 + 20, y0 + 134), short_note[:38], fill=TEXT_MUTED, font=f_sub)

    draw.line((0, height - 2, width, height - 2), fill=BORDER, width=2)
    return _png_bytes(img)
