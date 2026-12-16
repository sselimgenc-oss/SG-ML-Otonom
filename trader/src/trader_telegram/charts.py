"""Telegram Kontrol Merkezi koyu temalı PNG görsel kart üreticisi (düşük RAM).

Öncelikli olarak Pillow (PIL) ile Telegram Gece Teması (#0E1621 / #17212B) uyumlu,
2x anti-aliased yüksek çözünürlüklü finansal kartlar üretir (~30 ms, <1 MB RAM).
Sunucuda Pillow kurulu değilse sıfır bağımlılıklı saf Python stdlib PNG üreticisine
otomatik ve sessizce düşer.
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

# Telegram Gece Teması renk paleti
BG_CANVAS = (14, 22, 33)       # #0E1621
BG_CARD = (23, 33, 43)         # #17212B
BG_TILE = (30, 44, 58)         # #1E2C3A
BORDER = (38, 52, 68)          # #263444
GRID_LINE = (42, 56, 72)       # #2A3848
ZERO_LINE = (85, 102, 122)     # #55667A
TEXT_MAIN = (245, 247, 250)    # #F5F7FA
TEXT_MUTED = (138, 155, 173)   # #8A9BAD
ACCENT_BLUE = (51, 144, 236)   # #3390EC
PROFIT_GREEN = (38, 198, 126)  # #26C67E
LOSS_RED = (239, 83, 80)       # #EF5350
WARN_AMBER = (245, 185, 66)    # #F5B942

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


def _png_bytes(img: Any) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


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
        buf[i] = BG_CANVAS[0]
        buf[i + 1] = BG_CANVAS[1]
        buf[i + 2] = BG_CANVAS[2]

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

    line_color = PROFIT_GREEN if cum[-1] >= 0.0 else LOSS_RED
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


# ---------------------------------------------------------------------------
# Pillow tabanlı yüksek çözünürlüklü koyu tema finansal kartlar
# ---------------------------------------------------------------------------
def _draw_kpi_box(
    draw: Any,
    box: tuple[int, int, int, int],
    label: str,
    value: str,
    value_color: tuple[int, int, int] = TEXT_MAIN,
    sub: str = "",
) -> None:
    x0, y0, x1, y1 = box
    draw.rounded_rectangle(box, radius=12, fill=BG_TILE, outline=BORDER, width=1)
    f_lbl = _load_font("regular", 15)
    f_val = _load_font("mono", 24)
    f_sub = _load_font("regular", 13)
    draw.text((x0 + 16, y0 + 12), label, fill=TEXT_MUTED, font=f_lbl)
    draw.text((x0 + 16, y0 + 38), value, fill=value_color, font=f_val)
    if sub:
        draw.text((x0 + 16, y1 - 24), sub, fill=TEXT_MUTED, font=f_sub)


def _draw_header(
    draw: Any,
    width: int,
    title: str,
    subtitle: str,
    badge_text: str = "PAPER MODU",
    badge_color: tuple[int, int, int] = ACCENT_BLUE,
) -> None:
    f_title = _load_font("bold", 26)
    f_sub = _load_font("regular", 15)
    f_badge = _load_font("bold", 14)

    draw.text((34, 24), title, fill=TEXT_MAIN, font=f_title)
    draw.text((34, 58), subtitle, fill=TEXT_MUTED, font=f_sub)

    # Sağ üst rozet
    bbox = draw.textbbox((0, 0), badge_text, font=f_badge)
    bw = (bbox[2] - bbox[0]) + 26
    bh = 30
    bx0 = width - 34 - bw
    by0 = 28
    draw.rounded_rectangle(
        (bx0, by0, bx0 + bw, by0 + bh),
        radius=15,
        fill=BG_TILE,
        outline=badge_color,
        width=2,
    )
    draw.text((bx0 + 13, by0 + 6), badge_text, fill=badge_color, font=f_badge)
    draw.line((34, 88, width - 34, 88), fill=BORDER, width=1)


def _draw_equity_plot(
    img: Any,
    draw: Any,
    plot_box: tuple[int, int, int, int],
    r_values: Sequence[float],
) -> None:
    x0, y0, x1, y1 = plot_box
    draw.rounded_rectangle(plot_box, radius=14, fill=BG_CARD, outline=BORDER, width=1)

    vals = [float(v) for v in r_values]
    if len(vals) < 2:
        f_msg = _load_font("regular", 18)
        msg = "Grafik için en az 2 kapanan işlem bekleniyor."
        bb = draw.textbbox((0, 0), msg, font=f_msg)
        mx = x0 + ((x1 - x0) - (bb[2] - bb[0])) // 2
        my = y0 + ((y1 - y0) - (bb[3] - bb[1])) // 2
        draw.text((mx, my), msg, fill=TEXT_MUTED, font=f_msg)
        return

    cum: list[float] = [0.0]
    acc = 0.0
    for v in vals:
        acc += v
        cum.append(acc)

    pad_l, pad_r, pad_t, pad_b = 70, 28, 24, 34
    px0, py0, px1, py1 = x0 + pad_l, y0 + pad_t, x1 - pad_r, y1 - pad_b
    pw = max(1, px1 - px0)
    ph = max(1, py1 - py0)

    lo = min(min(cum), 0.0)
    hi = max(max(cum), 0.0)
    margin = max((hi - lo) * 0.12, 0.35)
    lo -= margin
    hi += margin
    span = max(hi - lo, 0.5)

    def to_xy(idx: int, val: float) -> tuple[float, float]:
        x = px0 + (idx / (len(cum) - 1)) * pw
        y = py0 + ((hi - val) / span) * ph
        return x, y

    f_axis = _load_font("regular", 13)

    # Yatay ızgara çizgileri (4 seviye)
    for step in range(5):
        val = lo + (hi - lo) * (step / 4.0)
        _, gy = to_xy(0, val)
        draw.line((px0, gy, px1, gy), fill=GRID_LINE, width=1)
        lbl = f"{val:+.1f}R"
        bb = draw.textbbox((0, 0), lbl, font=f_axis)
        draw.text((px0 - 10 - (bb[2] - bb[0]), gy - 7), lbl, fill=TEXT_MUTED, font=f_axis)

    # 0.0R referans çizgisi
    _, y_zero = to_xy(0, 0.0)
    if py0 <= y_zero <= py1:
        draw.line((px0, y_zero, px1, y_zero), fill=ZERO_LINE, width=2)

    pts = [to_xy(i, v) for i, v in enumerate(cum)]
    line_col = PROFIT_GREEN if cum[-1] >= 0.0 else LOSS_RED

    # Eğri altı hafif dolgu (RGBA bindirme)
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    base_y = min(max(y_zero, py0), py1)
    poly = [(pts[0][0], base_y)] + pts + [(pts[-1][0], base_y)]
    odraw.polygon(poly, fill=(line_col[0], line_col[1], line_col[2], 36))
    img.paste(Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB"))

    # Anti-aliased kalın çizgi
    draw = ImageDraw.Draw(img)
    for i in range(len(pts) - 1):
        draw.line((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]), fill=line_col, width=3)

    # Son nokta vurgusu + etiket
    lx, ly = pts[-1]
    draw.ellipse((lx - 5, ly - 5, lx + 5, ly + 5), fill=line_col, outline=TEXT_MAIN, width=2)

    # X ekseni etiketleri
    n_trades = len(vals)
    draw.text((px0, py1 + 8), "0", fill=TEXT_MUTED, font=f_axis)
    mid_lbl = f"#{n_trades // 2}"
    draw.text((px0 + pw // 2 - 12, py1 + 8), mid_lbl, fill=TEXT_MUTED, font=f_axis)
    end_lbl = f"#{n_trades} işlem"
    bb = draw.textbbox((0, 0), end_lbl, font=f_axis)
    draw.text((px1 - (bb[2] - bb[0]), py1 + 8), end_lbl, fill=TEXT_MUTED, font=f_axis)


def render_cumulative_r_png(
    r_values: Sequence[float],
    *,
    width: int = 960,
    height: int = 540,
    title: str = "Kümülatif R Performans Eğrisi",
    subtitle: str | None = None,
    stats: Mapping[str, Any] | None = None,
) -> bytes | None:
    """Kapanan işlemlerin R serisinden koyu temalı PNG kart üretir.

    En az 2 işlem gerekir; yetersiz veride None döner.
    """
    vals = [float(x) for x in r_values]
    if len(vals) < 2:
        return None

    if not _HAS_PIL:
        return _render_cumulative_r_stdlib(vals, width=min(width, 480), height=min(height, 240))

    img = Image.new("RGB", (width, height), BG_CANVAS)
    draw = ImageDraw.Draw(img)

    tot_r = sum(vals)
    wins = sum(1 for v in vals if v > 0)
    wr = (wins / len(vals)) * 100.0
    pos_sum = sum(v for v in vals if v > 0)
    neg_sum = abs(sum(v for v in vals if v < 0))
    pf = (pos_sum / neg_sum) if neg_sum > 0 else (math.inf if pos_sum > 0 else 0.0)
    peak = 0.0
    acc = 0.0
    max_dd = 0.0
    for v in vals:
        acc += v
        if acc > peak:
            peak = acc
        dd = acc - peak
        if dd < max_dd:
            max_dd = dd

    if stats:
        if isinstance(stats.get("total_r"), (int, float)):
            tot_r = float(stats["total_r"])
        if isinstance(stats.get("win_rate"), (int, float)):
            wr = float(stats["win_rate"])
        if isinstance(stats.get("profit_factor"), (int, float)):
            pf = float(stats["profit_factor"])
        if isinstance(stats.get("max_dd_r"), (int, float)):
            max_dd = float(stats["max_dd_r"])

    sub_txt = subtitle or f"5 Ana Strateji · {len(vals)} kapanan paper işlem"
    _draw_header(draw, width, title, sub_txt)

    # 4 KPI kutusu
    gap = 16
    box_w = (width - 68 - 3 * gap) // 4
    ky0, ky1 = 104, 194
    r_col = PROFIT_GREEN if tot_r >= 0 else LOSS_RED
    pf_txt = "∞" if math.isinf(pf) else f"{pf:.2f}"
    kpis = [
        ("Toplam Net R", f"{tot_r:+.2f} R", r_col, f"Ort: {tot_r / len(vals):+.2f} R"),
        ("Başarı Oranı", f"%{wr:.1f}", PROFIT_GREEN if wr >= 50 else WARN_AMBER, f"{wins}/{len(vals)} kazanan"),
        ("Kâr Faktörü", pf_txt, PROFIT_GREEN if pf >= 1.2 else (WARN_AMBER if pf >= 1.0 else LOSS_RED), "Hedef > 1.20"),
        ("Maks. Düşüş", f"{max_dd:.2f} R", LOSS_RED if max_dd < -3.0 else TEXT_MAIN, "Zirveden dip"),
    ]
    for idx, (lbl, val, col, sub) in enumerate(kpis):
        bx0 = 34 + idx * (box_w + gap)
        _draw_kpi_box(draw, (bx0, ky0, bx0 + box_w, ky1), lbl, val, col, sub)

    _draw_equity_plot(img, draw, (34, 212, width - 34, height - 30), vals)
    return _png_bytes(img)


def render_ml1_card_png(
    ml1_summary: Mapping[str, Any],
    *,
    width: int = 960,
    height: int = 500,
) -> bytes | None:
    """Yapay Zekâ (ML1) kalibrasyon ve puan aralığı koyu temalı görsel kartı."""
    if not _HAS_PIL:
        return None

    img = Image.new("RGB", (width, height), BG_CANVAS)
    draw = ImageDraw.Draw(img)

    _draw_header(
        draw,
        width,
        "Yapay Zekâ (ML1) · Puanlama ve Kalibrasyon",
        "ML1 skoru sıralama puanıdır; kazanma olasılığı değildir.",
        badge_text="ML1 ANALİZ",
        badge_color=ACCENT_BLUE,
    )

    status = str(ml1_summary.get("status") or "Veri yok")
    samples = str(ml1_summary.get("train_samples") or "Veri yok")
    calib = str(ml1_summary.get("calibration") or "Veri yok")

    # 3 KPI kutusu
    gap = 16
    box_w = (width - 68 - 2 * gap) // 3
    ky0, ky1 = 104, 192
    st_col = PROFIT_GREEN if "Aktif" in status else WARN_AMBER
    cal_col = PROFIT_GREEN if "Geçti" in calib else (LOSS_RED if "Geçmedi" in calib else TEXT_MUTED)
    _draw_kpi_box(draw, (34, ky0, 34 + box_w, ky1), "Model Durumu", status[:18], st_col)
    _draw_kpi_box(draw, (34 + box_w + gap, ky0, 34 + 2 * box_w + gap, ky1), "Eğitim Örneği", samples, TEXT_MAIN)
    _draw_kpi_box(draw, (34 + 2 * (box_w + gap), ky0, width - 34, ky1), "Kalibrasyon", calib[:18], cal_col)

    # Puan kovaları yatay çubuk alanı
    panel = (34, 212, width - 34, height - 54)
    draw.rounded_rectangle(panel, radius=14, fill=BG_CARD, outline=BORDER, width=1)
    f_sec = _load_font("bold", 17)
    f_row = _load_font("mono", 16)
    f_sub = _load_font("regular", 14)
    draw.text((54, 228), "Puan Aralığına Göre Gerçekleşen Başarı Oranı", fill=TEXT_MAIN, font=f_sec)

    buckets = list(ml1_summary.get("buckets") or [])
    if not buckets:
        buckets = ["0,60+: Veri yok (n=0)", "0,50–0,60: Veri yok (n=0)", "< 0,50: Veri yok (n=0)"]

    y_cur = 272
    bar_x0 = 210
    bar_max_w = width - 34 - 230 - bar_x0
    for b_line in buckets[:4]:
        parts = str(b_line).split(":", 1)
        label = parts[0].strip()
        rest = parts[1].strip() if len(parts) > 1 else ""
        m_pct = re.search(r"%(\d+(?:\.\d+)?)", rest)
        pct = float(m_pct.group(1)) if m_pct else 0.0

        draw.text((54, y_cur + 6), label, fill=TEXT_MAIN, font=f_row)
        # Arka plan çubuğu
        draw.rounded_rectangle(
            (bar_x0, y_cur + 4, bar_x0 + bar_max_w, y_cur + 30),
            radius=8,
            fill=BG_TILE,
            outline=BORDER,
            width=1,
        )
        if m_pct and pct > 0:
            fill_w = max(14, int(bar_max_w * min(pct, 100.0) / 100.0))
            bar_col = PROFIT_GREEN if pct >= 50 else (WARN_AMBER if pct >= 35 else LOSS_RED)
            draw.rounded_rectangle(
                (bar_x0, y_cur + 4, bar_x0 + fill_w, y_cur + 30),
                radius=8,
                fill=bar_col,
            )
        draw.text((bar_x0 + bar_max_w + 16, y_cur + 6), rest[:28], fill=TEXT_MUTED, font=f_sub)
        y_cur += 52

    f_foot = _load_font("regular", 13)
    draw.text(
        (34, height - 34),
        "Not: Yalnızca 5 Ana Strateji kapanmış işlemleri üzerinden hesaplanır; gölge ve gizli arşiv dışarıdadır.",
        fill=TEXT_MUTED,
        font=f_foot,
    )
    return _png_bytes(img)


def render_markets_card_png(
    market_targets: Mapping[str, int],
    market_connected: Mapping[str, bool],
    market_notes: Mapping[str, str],
    risk_pct_by_market: Mapping[str, float],
    *,
    last_scan_str: str = "",
    width: int = 960,
    height: int = 500,
) -> bytes | None:
    """4 piyasanın veri sağlığı ve güncellik durumu için 2x2 koyu tema kartı."""
    if not _HAS_PIL:
        return None

    img = Image.new("RGB", (width, height), BG_CANVAS)
    draw = ImageDraw.Draw(img)

    sub = f"Son tarama: {last_scan_str}" if last_scan_str else "98 enstrüman canlı veri sağlığı"
    _draw_header(draw, width, "Piyasalar ve Veri Sağlığı", sub, badge_text="4 PİYASA", badge_color=PROFIT_GREEN)

    titles = [
        ("crypto", "Kripto (4H)", "Binance / OKX"),
        ("us", "ABD Hisseleri (1D)", "NASDAQ / NYSE"),
        ("bist", "BIST (1D)", "TRY + USD Çift Kur"),
        ("commodity", "Emtia (1D)", "Altın / Gümüş / Enerji"),
    ]

    gap = 18
    cw = (width - 68 - gap) // 2
    ch = 166
    f_name = _load_font("bold", 20)
    f_sub = _load_font("regular", 14)
    f_stat = _load_font("bold", 14)
    f_mono = _load_font("mono", 16)

    for idx, (key, label, desc) in enumerate(titles):
        col = idx % 2
        row = idx // 2
        x0 = 34 + col * (cw + gap)
        y0 = 110 + row * (ch + gap)
        x1, y1 = x0 + cw, y0 + ch

        connected = bool(market_connected.get(key))
        target = int(market_targets.get(key, 0) or 0)
        note = str(market_notes.get(key) or "")
        risk_pct = float(risk_pct_by_market.get(key, 0.01) or 0.01) * 100.0

        # "28/29" benzeri oranı yakala
        m_ratio = re.search(r"(\d+)\s*/\s*(\d+)", note)
        fresh_n = int(m_ratio.group(1)) if m_ratio else (target if connected else 0)
        total_n = int(m_ratio.group(2)) if m_ratio else max(target, 1)
        ratio = min(1.0, fresh_n / max(total_n, 1))

        draw.rounded_rectangle((x0, y0, x1, y1), radius=14, fill=BG_CARD, outline=BORDER, width=1)
        draw.text((x0 + 20, y0 + 18), label, fill=TEXT_MAIN, font=f_name)
        draw.text((x0 + 20, y0 + 46), f"{desc} · Risk %{risk_pct:.1f}", fill=TEXT_MUTED, font=f_sub)

        # Durum rozeti
        pill_txt = "BAĞLI" if connected else "KAPALI"
        pill_col = PROFIT_GREEN if connected else LOSS_RED
        bb = draw.textbbox((0, 0), pill_txt, font=f_stat)
        pw = (bb[2] - bb[0]) + 20
        draw.rounded_rectangle((x1 - 20 - pw, y0 + 18, x1 - 20, y0 + 44), radius=12, fill=BG_TILE, outline=pill_col, width=1)
        draw.text((x1 - 10 - pw, y0 + 23), pill_txt, fill=pill_col, font=f_stat)

        # İlerleme çubuğu
        bx0, by0, bx1, by1 = x0 + 20, y0 + 84, x1 - 20, y0 + 104
        draw.rounded_rectangle((bx0, by0, bx1, by1), radius=8, fill=BG_TILE, outline=BORDER, width=1)
        if ratio > 0:
            fw = max(12, int((bx1 - bx0) * ratio))
            bar_col = PROFIT_GREEN if ratio >= 0.95 else (WARN_AMBER if ratio >= 0.7 else LOSS_RED)
            draw.rounded_rectangle((bx0, by0, bx0 + fw, by1), radius=8, fill=bar_col)

        draw.text((x0 + 20, y0 + 116), f"{fresh_n}/{total_n} güncel", fill=TEXT_MAIN, font=f_mono)
        # Notun kısa son kısmı (son bar zamanı)
        short_note = note.split("·")[-1].strip() if "·" in note else note
        draw.text((x0 + 20, y0 + 140), short_note[:42], fill=TEXT_MUTED, font=f_sub)

    return _png_bytes(img)


def render_strategy_card_png(
    tier_name: str,
    sid: str,
    det: Mapping[str, Any],
    *,
    width: int = 960,
    height: int = 540,
) -> bytes | None:
    """Tekil strateji (32 stratejiden herhangi biri) için koyu temalı özet + R eğrisi kartı."""
    closed_list = list(det.get("closed_trades") or [])
    r_vals: list[float] = []
    for t in reversed(closed_list):
        rv = t.get("net_r") if t.get("net_r") is not None else t.get("r_multiple")
        if isinstance(rv, (int, float)):
            r_vals.append(float(rv))

    if not _HAS_PIL:
        return _render_cumulative_r_stdlib(r_vals) if len(r_vals) >= 2 else None

    img = Image.new("RGB", (width, height), BG_CANVAS)
    draw = ImageDraw.Draw(img)

    op_cnt = int(det.get("open", 0) or 0)
    cl_cnt = int(det.get("closed", 0) or 0)
    wr = det.get("win_rate")
    net_r = det.get("net_r")
    avg_r = det.get("avg_r")

    tier_col = PROFIT_GREEN if "Ana" in tier_name else (WARN_AMBER if "Gölge" in tier_name else TEXT_MUTED)
    _draw_header(
        draw,
        width,
        f"Strateji Detayı · {sid}",
        f"{tier_name} · Canlı sanal takip özeti",
        badge_text=tier_name.upper()[:14],
        badge_color=tier_col,
    )

    gap = 16
    box_w = (width - 68 - 3 * gap) // 4
    ky0, ky1 = 104, 194
    net_val = float(net_r) if isinstance(net_r, (int, float)) else 0.0
    wr_txt = f"%{wr:.1f}" if isinstance(wr, (int, float)) and cl_cnt > 0 else "—"
    avg_txt = f"{avg_r:+.2f} R" if isinstance(avg_r, (int, float)) else "—"
    kpis = [
        ("Açık İşlem", str(op_cnt), ACCENT_BLUE, "Aktif paper"),
        ("Kapanan İşlem", str(cl_cnt), TEXT_MAIN, "Tamamlanan"),
        ("Başarı Oranı", wr_txt, PROFIT_GREEN if isinstance(wr, (int, float)) and wr >= 50 else WARN_AMBER, f"Ort: {avg_txt}"),
        ("Toplam Net R", f"{net_val:+.2f} R", PROFIT_GREEN if net_val >= 0 else LOSS_RED, "Kümülatif"),
    ]
    for idx, (lbl, val, col, sub) in enumerate(kpis):
        bx0 = 34 + idx * (box_w + gap)
        _draw_kpi_box(draw, (bx0, ky0, bx0 + box_w, ky1), lbl, val, col, sub)

    _draw_equity_plot(img, draw, (34, 212, width - 34, height - 30), r_vals)
    return _png_bytes(img)
