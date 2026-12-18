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
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Koyu lacivert / turkuaz görsel sistem renkleri
BG_TOP = (16, 54, 72)          # #103648
BG_BOTTOM = (15, 33, 54)       # #0F2136
BG_CARD = (26, 44, 61)         # #1A2C3D
BG_TILE = (24, 52, 72)         # #183448 (yarı şeffaf cam kutu etkisi)
BORDER = (52, 83, 100)         # #345364
GRID_LINE = (38, 62, 84)       # #263E54
ZERO_LINE = (112, 148, 178)    # #7094B2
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


def _fmt_tr_int(val: int) -> str:
    return f"{int(val):,}".replace(",", ".")


def _parse_iso_to_tr_date(raw: Any) -> str | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        dt = raw if raw.tzinfo is not None else raw.replace(tzinfo=timezone.utc)
    elif isinstance(raw, str) and raw.strip():
        s = raw.strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    else:
        return None
    tr_tz = timezone(timedelta(hours=3))
    return dt.astimezone(tr_tz).strftime("%d.%m.%Y")


def _format_date_range_label(
    date_range: str | None,
    perf_data: Mapping[str, Any] | None,
) -> str:
    if isinstance(date_range, str) and date_range.strip():
        return date_range.strip()
    if isinstance(perf_data, Mapping):
        dr = perf_data.get("date_range")
        if isinstance(dr, str) and dr.strip():
            return dr.strip()
        d0 = _parse_iso_to_tr_date(perf_data.get("date_start"))
        d1 = _parse_iso_to_tr_date(perf_data.get("date_end"))
        if d0 and d1:
            return d0 if d0 == d1 else f"{d0} – {d1}"
        if d0 or d1:
            return d0 or d1 or ""
    return "Tarih aralığı yok"


def build_performance_card_metadata(
    *,
    period_label: str,
    perf_data: Mapping[str, Any] | None,
    r_values: Sequence[float],
    date_range: str | None = None,
    strategy_count: int | None = None,
    history_truncated: bool = False,
    history_limit: int | None = None,
    total_available: int | None = None,
) -> dict[str, Any]:
    """Performans / Kümülatif R kartı metin ve kapsam özetini tek yerde üretir."""
    vals = [float(v) for v in r_values]
    pd_map = perf_data if isinstance(perf_data, Mapping) else {}
    n_reported = int(pd_map.get("n", 0) or 0)
    n = n_reported if n_reported > 0 else len(vals)

    tot_r = pd_map.get("total_r")
    if not isinstance(tot_r, (int, float)) and vals:
        tot_r = math.fsum(vals)

    wr = pd_map.get("win_rate")
    if not isinstance(wr, (int, float)) and vals:
        wr = (sum(1 for v in vals if v > 0.0) / len(vals)) * 100.0

    # Strateji sayısı yalnız veri kapsamından geliyorsa gösterilir (sabit sayı yazılmaz).
    sc: int | None = strategy_count if (isinstance(strategy_count, int) and strategy_count > 0) else None
    if sc is None:
        raw_sc = pd_map.get("strategy_count")
        if isinstance(raw_sc, int) and raw_sc > 0:
            sc = raw_sc

    # Geçmiş sınırı kontrolü: açık bayrak, perf_data bayrağı veya gösterilen < toplam
    trunc_flag = bool(history_truncated or pd_map.get("history_truncated"))
    lim = history_limit if isinstance(history_limit, int) and history_limit > 0 else None
    if lim is None:
        raw_lim = pd_map.get("history_limit")
        if isinstance(raw_lim, int) and raw_lim > 0:
            lim = raw_lim
    tot_avail = total_available if isinstance(total_available, int) and total_available > 0 else None
    if tot_avail is None:
        raw_tot = pd_map.get("total_available")
        if isinstance(raw_tot, int) and raw_tot > 0:
            tot_avail = raw_tot
    if len(vals) > 0 and n_reported > len(vals):
        trunc_flag = True
        if tot_avail is None:
            tot_avail = n_reported
        if lim is None:
            lim = len(vals)

    truncation_text: str | None = None
    if trunc_flag:
        shown = len(vals) if len(vals) > 0 else (lim or n)
        if tot_avail is not None and tot_avail > shown:
            truncation_text = (
                f"Geçmiş sınırı: son {_fmt_tr_int(shown)}/{_fmt_tr_int(tot_avail)} kayıt gösteriliyor"
            )
        elif lim is not None:
            truncation_text = (
                f"Geçmiş sınırı (son {_fmt_tr_int(lim)}): tüm kayıtlar gösterilemiyor"
            )
        else:
            truncation_text = "Geçmiş sınırı nedeniyle tüm kayıtlar gösterilemiyor"

    clean_period = (period_label or "Tüm dönem").strip()
    trade_count_text = f"{_fmt_tr_int(n)} işlem"
    scope_parts = [clean_period, trade_count_text]
    if sc is not None and n > 0:
        scope_parts.append(f"{_fmt_tr_int(sc)} strateji")
    scope_text = " · ".join(scope_parts)

    date_range_text = _format_date_range_label(date_range, pd_map) if n > 0 else "Tarih aralığı yok"

    if isinstance(tot_r, (int, float)) and n > 0:
        hero_text = f"{_fmt_tr_num(float(tot_r), 2, signed=True)} R"
    else:
        hero_text = "Veri yok"

    last_cum_r = math.fsum(vals) if vals else (float(tot_r) if isinstance(tot_r, (int, float)) and n > 0 else None)
    last_value_text = (
        f"Son: {_fmt_tr_num(last_cum_r, 2, signed=True)} R"
        if last_cum_r is not None and len(vals) >= 1
        else None
    )

    wins = sum(1 for v in vals if v > 0.0) if (len(vals) == n and n > 0) else None
    if wins is None and isinstance(pd_map.get("wins"), int) and n > 0:
        wins = int(pd_map["wins"])

    return {
        "n": n,
        "total_r": float(tot_r) if isinstance(tot_r, (int, float)) and n > 0 else None,
        "win_rate": float(wr) if isinstance(wr, (int, float)) and n > 0 else None,
        "wins": wins,
        "strategy_count": sc if n > 0 else None,
        "period_label": clean_period,
        "trade_count_text": trade_count_text,
        "scope_text": scope_text,
        "date_range_text": date_range_text,
        "hero_text": hero_text,
        "last_value_text": last_value_text,
        "last_cum_r": last_cum_r,
        "history_truncated": trunc_flag,
        "truncation_text": truncation_text,
        "unit_note": "Risk birimi (R) · Parasal getiri değil",
    }


def _draw_curve_panel(
    img: Any,
    plot_box: tuple[int, int, int, int],
    r_values: Sequence[float],
    *,
    show_header: bool = True,
) -> None:
    x0, y0, x1, y1 = plot_box
    box_h = y1 - y0
    compact = box_h < 280 or not show_header

    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(plot_box, radius=18, fill=BG_CARD, outline=BORDER, width=2)

    vals = [float(v) for v in r_values]
    if len(vals) < 1:
        return

    cum: list[float] = [0.0]
    acc = 0.0
    for v in vals:
        acc += v
        cum.append(acc)

    line_col = PROFIT_GREEN if cum[-1] > 0.0 else (LOSS_CORAL if cum[-1] < 0.0 else ACCENT_TEAL)

    if compact:
        pad_l, pad_r, pad_t, pad_b = 104, 28, 22, 36
        f_axis = _load_font("bold", 20)
        line_w = 5
        dot_r = 7
    else:
        pad_l, pad_r, pad_t, pad_b = 148, 34, 72, 56
        f_axis = _load_font("bold", 27)
        f_hdr = _load_font("bold", 28)
        f_pill = _load_font("bold", 28)
        line_w = 6
        dot_r = 10

        # Panel başlığı (sol) ve Son değer rozeti (sağ)
        draw.text((x0 + 24, y0 + 18), "Kümülatif R Eğrisi", fill=TEXT_MAIN, font=f_hdr)
        last_lbl = f"Son: {_fmt_tr_num(cum[-1], 2, signed=True)} R"
        pbb = draw.textbbox((0, 0), last_lbl, font=f_pill)
        pw_txt = pbb[2] - pbb[0]
        ph_txt = pbb[3] - pbb[1]
        pill_x1 = x1 - 22
        pill_x0 = pill_x1 - pw_txt - 28
        pill_y0 = y0 + 12
        pill_y1 = pill_y0 + ph_txt + 18
        draw.rounded_rectangle(
            (pill_x0, pill_y0, pill_x1, pill_y1),
            radius=12,
            fill=BG_TILE,
            outline=line_col,
            width=2,
        )
        draw.text((pill_x0 + 14, pill_y0 + 7), last_lbl, fill=line_col, font=f_pill)

    px0, py0, px1, py1 = x0 + pad_l, y0 + pad_t, x1 - pad_r, y1 - pad_b
    pw = max(1, px1 - px0)
    ph = max(1, py1 - py0)

    lo = min(min(cum), 0.0)
    hi = max(max(cum), 0.0)
    span_raw = hi - lo
    margin = max(span_raw * 0.16, 0.35)
    lo -= margin
    hi += margin
    span = max(hi - lo, 0.5)

    def to_xy(idx: int, val: float) -> tuple[float, float]:
        x = px0 + (idx / max(1, len(cum) - 1)) * pw
        y = py0 + ((hi - val) / span) * ph
        return x, y

    # Y-ekseni: mobilde çakışmayan 3 veya 4 seviye
    tick_count = 3 if compact else 4
    min_gap = 34 if compact else 44
    last_gy: float | None = None
    for step in range(tick_count):
        val = hi - (hi - lo) * (step / max(1, tick_count - 1))
        _, gy = to_xy(0, val)
        if last_gy is not None and abs(gy - last_gy) < min_gap:
            continue
        last_gy = gy
        draw.line((px0, gy, px1, gy), fill=GRID_LINE, width=1)
        lbl = f"{_fmt_tr_num(val, 1, signed=True)}R"
        bb = draw.textbbox((0, 0), lbl, font=f_axis)
        tw = bb[2] - bb[0]
        th = bb[3] - bb[1]
        draw.text((px0 - 14 - tw, gy - th / 2 - 2), lbl, fill=TEXT_MUTED, font=f_axis)

    # Sıfır çizgisi (belirgin)
    _, y_zero = to_xy(0, 0.0)
    if py0 <= y_zero <= py1:
        draw.line((px0, y_zero, px1, y_zero), fill=ZERO_LINE, width=3)

    pts = [to_xy(i, v) for i, v in enumerate(cum)]

    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    base_y = min(max(y_zero, py0), py1)
    poly = [(pts[0][0], base_y)] + pts + [(pts[-1][0], base_y)]
    odraw.polygon(poly, fill=(line_col[0], line_col[1], line_col[2], 44))
    img.paste(Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB"))

    draw = ImageDraw.Draw(img)
    for i in range(len(pts) - 1):
        draw.line((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]), fill=line_col, width=line_w)

    # Tek işlemde başlangıç noktasını da belirgin göster
    if len(vals) == 1:
        sx, sy = pts[0]
        draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=TEXT_MUTED, outline=BG_CARD, width=2)

    lx, ly = pts[-1]
    draw.ellipse((lx - dot_r, ly - dot_r, lx + dot_r, ly + dot_r), fill=line_col, outline=TEXT_MAIN, width=3)

    # X-ekseni etiketleri
    n_trades = len(vals)
    y_lbl = py1 + (8 if compact else 14)
    draw.text((px0, y_lbl), "0", fill=TEXT_MUTED, font=f_axis)
    if not compact and n_trades >= 4:
        mid_lbl = f"#{n_trades // 2}"
        mbb = draw.textbbox((0, 0), mid_lbl, font=f_axis)
        mx = px0 + pw / 2 - (mbb[2] - mbb[0]) / 2
        draw.text((mx, y_lbl), mid_lbl, fill=TEXT_MUTED, font=f_axis)
    end_lbl = f"#{_fmt_tr_int(n_trades)} işlem"
    ebb = draw.textbbox((0, 0), end_lbl, font=f_axis)
    draw.text((px1 - (ebb[2] - ebb[0]), y_lbl), end_lbl, fill=TEXT_MUTED, font=f_axis)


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
    closed_count: int = 0,
    net_r: float | None = None,
    mode_badge: str = "SANAL İŞLEM",
    period_label: str = "Tüm dönem",
    unique_instruments_count: int | None = None,
    fresh_instruments: int | None = None,
    target_instruments: int | None = None,
    delayed_markets_note: str | None = None,
    width: int = 960,
    height: int = 410,
) -> bytes | None:
    """SG-ML-Telegram Ana Menü kartı: Sinyal, Açık işlem/Benzersiz enstrüman ve Piyasa tazeliği (Net R yok)."""
    _ = (closed_count, net_r, period_label)  # Geriye dönük imza uyumu; ana menüde toplam Net R gösterilmez.
    if not _HAS_PIL:
        return None

    img = _make_gradient_canvas(width, height)
    draw = ImageDraw.Draw(img)
    _draw_brand_bar(draw, width, "SG-ML-Otonom", mode_badge)

    uniq_count = unique_instruments_count if isinstance(unique_instruments_count, int) else open_count

    # İki eşit cam kutu (Yeni sinyal | Açık işlem + benzersiz enstrüman)
    gap = 20
    box_w = (width - 80 - gap) // 2
    by0, by1 = 92, 248
    f_lbl = _load_font("regular", 26)
    f_num = _load_font("bold", 62)
    f_sub = _load_font("regular", 22)

    cards = (
        ("Yeni sinyal", str(signals_count), "Geçerli aktif kayıt"),
        ("Açık işlem", str(open_count), f"{uniq_count} benzersiz enstrüman"),
    )
    for idx, (lbl, val, sub) in enumerate(cards):
        bx0 = 40 + idx * (box_w + gap)
        draw.rounded_rectangle((bx0, by0, bx0 + box_w, by1), radius=18, fill=BG_TILE, outline=BORDER, width=1)
        draw.text((bx0 + 24, by0 + 16), lbl, fill=TEXT_MUTED, font=f_lbl)
        draw.text((bx0 + 24, by0 + 48), val, fill=TEXT_MAIN, font=f_num)
        draw.text((bx0 + 24, by0 + 118), sub, fill=ACCENT_TEAL if idx == 1 else TEXT_MUTED, font=f_sub)

    # Alt şerit: Piyasa tazeliği ve geciken piyasa özeti (Net R gösterilmez)
    sy0, sy1 = 268, 380
    draw.rounded_rectangle((40, sy0, width - 40, sy1), radius=18, fill=BG_TILE, outline=BORDER, width=1)
    f_st_title = _load_font("bold", 28)
    f_st_sub = _load_font("regular", 23)

    if isinstance(fresh_instruments, int) and isinstance(target_instruments, int) and target_instruments > 0:
        ratio_txt = f"Piyasa tazeliği: {fresh_instruments}/{target_instruments} enstrüman güncel"
        has_delay = bool(delayed_markets_note) or fresh_instruments < target_instruments
        title_col = WARN_AMBER if has_delay else PROFIT_GREEN
    else:
        ratio_txt = "Kapsam doğrulanamadı"
        has_delay = True
        title_col = WARN_AMBER

    if delayed_markets_note:
        note_clean = delayed_markets_note if len(delayed_markets_note) <= 58 else delayed_markets_note[:55] + "..."
        sub_txt = f"Geciken / eksik: {note_clean}"
        sub_col = LOSS_CORAL
    else:
        sub_txt = "Gecikmiş piyasa uyarısı yok · Emir kilidi aktif"
        sub_col = TEXT_MUTED

    draw.text((64, sy0 + 20), ratio_txt, fill=title_col, font=f_st_title)
    draw.text((64, sy0 + 62), sub_txt, fill=sub_col, font=f_st_sub)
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
    title: str = "Performans",
    date_range: str | None = None,
    strategy_count: int | None = None,
    history_truncated: bool = False,
    history_limit: int | None = None,
    total_available: int | None = None,
) -> bytes | None:
    """SG-ML-Telegram Performans kartı: 360px mobilde okunur Net R + Kapsam + Kümülatif R Eğrisi."""
    vals = [float(v) for v in r_values]
    if not _HAS_PIL:
        return _render_cumulative_r_stdlib(vals) if len(vals) >= 2 else None

    meta = build_performance_card_metadata(
        period_label=period_label,
        perf_data=perf_data,
        r_values=vals,
        date_range=date_range,
        strategy_count=strategy_count,
        history_truncated=history_truncated,
        history_limit=history_limit,
        total_available=total_available,
    )

    has_curve = len(vals) >= 1
    trunc_txt = meta["truncation_text"]
    trunc_h = 62 if trunc_txt else 0
    curve_h = 392 if has_curve else 148
    height = 312 + trunc_h + curve_h + 26

    img = _make_gradient_canvas(width, height)
    draw = ImageDraw.Draw(img)

    # Üst marka / başlık bandı
    f_title = _load_font("bold", 38)
    f_badge = _load_font("bold", 22)
    draw.text((36, 24), (title or "Performans")[:28], fill=BRAND_TEAL, font=f_title)
    badge_txt = (mode_badge or "SANAL İŞLEM")[:18]
    bbb = draw.textbbox((0, 0), badge_txt, font=f_badge)
    bw = (bbb[2] - bbb[0]) + 24
    bh = (bbb[3] - bbb[1]) + 14
    draw.rounded_rectangle(
        (width - 36 - bw, 26, width - 36, 26 + bh),
        radius=12,
        fill=BG_TILE,
        outline=BORDER,
        width=2,
    )
    draw.text((width - 36 - bw + 12, 31), badge_txt, fill=TEXT_MUTED, font=f_badge)

    # Dönem + işlem sayısı + veri kapsamındaki strateji sayısı
    f_scope = _load_font("bold", 30)
    f_date = _load_font("bold", 25)
    f_unit = _load_font("regular", 23)
    draw.text((36, 82), meta["scope_text"], fill=TEXT_MAIN, font=f_scope)

    # Tarih aralığı (sol) + Risk birimi notu (sağ, parasal getiri olmadığını netleştirir)
    draw.text((36, 122), meta["date_range_text"], fill=BRAND_TEAL, font=f_date)
    unit_txt = meta["unit_note"]
    ubb = draw.textbbox((0, 0), unit_txt, font=f_unit)
    if (36 + (draw.textbbox((0, 0), meta["date_range_text"], font=f_date)[2])) < (width - 36 - (ubb[2] - ubb[0]) - 16):
        draw.text((width - 36 - (ubb[2] - ubb[0]), 124), unit_txt, fill=TEXT_MUTED, font=f_unit)

    # Hero Net R (sol) + İşlem / Başarı kutusu (sağ)
    n = int(meta["n"])
    tot_r = meta["total_r"]
    wr = meta["win_rate"]
    f_hero = _load_font("bold", 92)
    if isinstance(tot_r, (int, float)) and n > 0:
        hero_col = PROFIT_GREEN if tot_r > 0 else (LOSS_CORAL if tot_r < 0 else TEXT_MAIN)
    else:
        hero_col = TEXT_MUTED
    draw.text((36, 166), meta["hero_text"], fill=hero_col, font=f_hero)

    # Sağ bilgi kutusu (İşlem & Başarı oranı)
    box_x0, box_y0, box_x1, box_y1 = width - 36 - 310, 168, width - 36, 266
    draw.rounded_rectangle((box_x0, box_y0, box_x1, box_y1), radius=16, fill=BG_TILE, outline=BORDER, width=2)
    f_stat_lbl = _load_font("regular", 23)
    f_stat_val = _load_font("bold", 34)
    if isinstance(wr, (int, float)) and n > 0:
        wins = meta["wins"]
        top_lbl = f"Başarı ({wins}/{n} kazanç)" if isinstance(wins, int) else "Başarı oranı"
        val_txt = f"%{_fmt_tr_num(wr, 1)}"
        val_col = ACCENT_TEAL
    else:
        top_lbl = "Kapanan işlem"
        val_txt = "0 işlem"
        val_col = TEXT_MUTED
    draw.text((box_x0 + 20, box_y0 + 14), top_lbl, fill=TEXT_MUTED, font=f_stat_lbl)
    draw.text((box_x0 + 20, box_y0 + 48), val_txt, fill=val_col, font=f_stat_val)

    # Başarı oranı ince çubuğu
    bar_y0, bar_y1 = 282, 296
    draw.rounded_rectangle((36, bar_y0, width - 36, bar_y1), radius=7, fill=BAR_TRACK)
    if isinstance(wr, (int, float)) and n > 0:
        pct = max(0.0, min(100.0, float(wr)))
        if pct > 0:
            fw = max(16, int((width - 72) * (pct / 100.0)))
            draw.rounded_rectangle((36, bar_y0, 36 + fw, bar_y1), radius=7, fill=ACCENT_TEAL)

    y_cursor = 312
    # Geçmiş sınırı uyarısı (varsa)
    if trunc_txt:
        draw.rounded_rectangle(
            (36, y_cursor, width - 36, y_cursor + 48),
            radius=12,
            fill=BG_TILE,
            outline=WARN_AMBER,
            width=2,
        )
        f_warn = _load_font("bold", 24)
        draw.text((54, y_cursor + 10), trunc_txt, fill=WARN_AMBER, font=f_warn)
        y_cursor += trunc_h

    if has_curve:
        _draw_curve_panel(img, (36, y_cursor, width - 36, height - 26), vals, show_header=True)
    else:
        draw.rounded_rectangle(
            (36, y_cursor, width - 36, height - 26),
            radius=18,
            fill=BG_CARD,
            outline=BORDER,
            width=2,
        )
        f_empty = _load_font("bold", 30)
        f_empty_sub = _load_font("regular", 24)
        draw.text((62, y_cursor + 34), "Bu dönem için kapanan işlem verisi yok", fill=TEXT_MAIN, font=f_empty)
        draw.text(
            (62, y_cursor + 78),
            "Risk birimi (R) eğrisi ilk kapanan işlemle birlikte çizilir.",
            fill=TEXT_MUTED,
            font=f_empty_sub,
        )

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
    title: str = "Kümülatif R",
    subtitle: str | None = None,
    stats: Mapping[str, Any] | None = None,
    date_range: str | None = None,
    strategy_count: int | None = None,
    history_truncated: bool = False,
    history_limit: int | None = None,
    total_available: int | None = None,
) -> bytes | None:
    """En az 2 kapanan işlemle mobil okunaklı kümülatif R PNG kartı üretir."""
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
        title=title or "Kümülatif R",
        date_range=date_range,
        strategy_count=strategy_count,
        history_truncated=history_truncated,
        history_limit=history_limit,
        total_available=total_available,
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
        scope_missing = target <= 0 and not (m_ratio and int(m_ratio.group(2)) > 0)
        fresh_n = int(m_ratio.group(1)) if m_ratio else (target if connected else 0)
        total_n = int(m_ratio.group(2)) if m_ratio else target
        ratio = 0.0 if (scope_missing or total_n <= 0) else min(1.0, fresh_n / max(total_n, 1))

        draw.rounded_rectangle((x0, y0, x1, y1), radius=16, fill=BG_CARD, outline=BORDER, width=1)
        draw.text((x0 + 20, y0 + 16), label, fill=TEXT_MAIN, font=f_name)
        draw.text((x0 + 20, y0 + 46), f"{desc} · Risk %{_fmt_tr_num(risk_pct, 1)}", fill=TEXT_MUTED, font=f_sub)

        if scope_missing:
            pill_txt = "BELİRSİZ"
            pill_col = WARN_AMBER
        else:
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

        cnt_label = "Kapsam doğrulanamadı" if scope_missing else f"{fresh_n}/{total_n} güncel"
        draw.text((x0 + 20, y0 + 110), cnt_label, fill=WARN_AMBER if scope_missing else TEXT_MAIN, font=f_mono)
        short_note = note.split("·")[-1].strip() if "·" in note else note
        draw.text((x0 + 20, y0 + 134), short_note[:38], fill=TEXT_MUTED, font=f_sub)

    draw.line((0, height - 2, width, height - 2), fill=BORDER, width=2)
    return _png_bytes(img)
