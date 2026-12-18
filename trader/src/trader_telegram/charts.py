"""SG-ML-Otonom Telegram Kontrol Merkezi mobil PNG grafik üreticisi (Faz 4).

3 Mobil Grafik:
1) Kümülatif R + Underwater Drawdown Alt Bandı (`render_performance_card_png`, `render_strategy_card_png`)
2) 32 Strateji Karşılaştırma Grafiği — "Eleme Panosu" (`render_strategy_ranking_png`)
3) 4 Piyasa Katkı Grafiği (`render_market_contribution_png`)

Kırmızı çizgiler:
- Tüm sayısal girdilerde `math.isfinite` filtresi (NaN/inf asla çökmez).
- N > 300 için min/max zarfını koruyan downsampling (`_downsample_minmax`).
- `textbbox` ile piksel-ölçümlü metin sığdırma (taşma yok).
- 360px mobilde rahat okunan >= 24 px fontlar.
- Pillow veya Türkçe glif destekli TTF font yoksa fail-closed `None` (bozuk kutucuklu veya etiketsiz stdlib PNG yok).
"""
from __future__ import annotations

import io
import math
import struct
import zlib
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Koyu lacivert / turkuaz görsel sistem renkleri
BG_TOP = (16, 54, 72)            # #103648
BG_BOTTOM = (15, 33, 54)         # #0F2136
BG_CARD = (26, 44, 61)           # #1A2C3D
BG_TILE = (24, 52, 72)           # #183448
BORDER = (52, 83, 100)           # #345364
GRID_LINE = (38, 62, 84)         # #263E54
ZERO_LINE = (112, 148, 178)      # #7094B2
PEAK_LINE = (138, 172, 198)      # #8AACC6 (high-water mark)
BAR_TRACK = (46, 68, 92)         # #2E445C
TEXT_MAIN = (243, 248, 255)      # #F3F8FF
TEXT_MUTED = (182, 203, 221)     # #B6CBDD
ACCENT_TEAL = (100, 224, 205)    # #64E0CD
BRAND_TEAL = (135, 236, 219)     # #87ECDB
PROFIT_GREEN = (52, 211, 153)    # #34D399
PROFIT_MUTED = (62, 134, 118)    # #3E8676 (n < 30 soluk yeşil)
LOSS_CORAL = (255, 138, 128)     # #FF8A80
LOSS_MUTED = (164, 98, 104)      # #A46268 (n < 30 soluk kırmızı)
WARN_AMBER = (239, 188, 105)     # #EFBC69
DD_RED = (244, 114, 114)         # #F47272

MIN_SAMPLE_WARN = 30
DOWNSAMPLE_MAX_POINTS = 300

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


def _find_ttf_path(kind: str) -> str | None:
    candidates = {
        "regular": _FONT_REGULAR_CANDIDATES,
        "bold": _FONT_BOLD_CANDIDATES,
        "mono": _FONT_MONO_CANDIDATES,
    }.get(kind, _FONT_REGULAR_CANDIDATES)
    for path in candidates:
        if Path(path).is_file():
            return path
    # Yedek olarak regular/bold TTF dene (Türkçe glif desteği olan)
    for fallback in (_FONT_REGULAR_CANDIDATES, _FONT_BOLD_CANDIDATES):
        for path in fallback:
            if Path(path).is_file():
                return path
    return None


def _load_ttf_font(kind: str, size: int) -> Any | None:
    """Türkçe glif destekli gerçek TTF font yükler; yoksa fail-closed None döner."""
    if not _HAS_PIL:
        return None
    key = (kind, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    path = _find_ttf_path(kind)
    if not path:
        return None
    try:
        font = ImageFont.truetype(path, size=size)
    except OSError:
        return None
    _FONT_CACHE[key] = font
    return font


def _can_render_png() -> bool:
    """Pillow ve Türkçe glif destekli TTF font hazırsa True, aksi halde fail-closed False."""
    if not _HAS_PIL:
        return False
    return _load_ttf_font("regular", 24) is not None and _load_ttf_font("bold", 24) is not None


def _finite_float(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        fv = float(val)
        return fv if math.isfinite(fv) else None
    try:
        fv = float(val)
    except (TypeError, ValueError):
        return None
    return fv if math.isfinite(fv) else None


def _clean_r_series(r_values: Sequence[Any]) -> list[float]:
    """Sonlu olmayan (NaN/inf/None/bool) değerleri güvenli biçimde süzer."""
    out: list[float] = []
    for raw in r_values:
        fv = _finite_float(raw)
        if fv is not None:
            out.append(fv)
    return out


def _downsample_minmax(
    series: Sequence[float],
    max_points: int = DOWNSAMPLE_MAX_POINTS,
) -> list[tuple[int, float]]:
    """N > max_points için min/max zarfını ve ilk/son noktayı koruyan downsampling."""
    n = len(series)
    if n == 0:
        return []
    if n <= max_points or max_points < 4:
        return [(i, float(series[i])) for i in range(n)]

    result: list[tuple[int, float]] = [(0, float(series[0]))]
    inner_n = n - 2
    buckets = max(1, (max_points - 2) // 2)
    step = inner_n / buckets
    for b in range(buckets):
        start = 1 + int(b * step)
        end = 1 + int((b + 1) * step)
        if b == buckets - 1:
            end = n - 1
        if start >= end:
            continue
        min_idx = start
        max_idx = start
        min_val = float(series[start])
        max_val = min_val
        for idx in range(start + 1, end):
            v = float(series[idx])
            if v < min_val:
                min_val = v
                min_idx = idx
            if v > max_val:
                max_val = v
                max_idx = idx
        if min_idx == max_idx:
            result.append((min_idx, min_val))
        elif min_idx < max_idx:
            result.append((min_idx, min_val))
            result.append((max_idx, max_val))
        else:
            result.append((max_idx, max_val))
            result.append((min_idx, min_val))
    result.append((n - 1, float(series[-1])))
    return result


def _text_width(draw: Any, text: str, font: Any) -> int:
    if not text:
        return 0
    bb = draw.textbbox((0, 0), text, font=font)
    return max(0, int(bb[2] - bb[0]))


def _text_height(draw: Any, text: str, font: Any) -> int:
    if not text:
        return 0
    bb = draw.textbbox((0, 0), text, font=font)
    return max(0, int(bb[3] - bb[1]))


def _fit_text(draw: Any, text: str, font: Any, max_width: int) -> str:
    """textbbox ile piksel-ölçümlü sığdırma; taşarsa '…' ile güvenli kırpar."""
    s = str(text or "")
    if max_width <= 0 or not s:
        return ""
    if _text_width(draw, s, font) <= max_width:
        return s
    ell = "…"
    if _text_width(draw, ell, font) > max_width:
        return ""
    lo, hi = 0, len(s)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        cand = s[:mid].rstrip() + ell
        if _text_width(draw, cand, font) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return s[:lo].rstrip() + ell


def _fmt_tr_num(val: float, dec: int = 2, signed: bool = False) -> str:
    if not math.isfinite(val):
        return "—"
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


def _fmt_tr_int(val: int) -> str:
    return f"{int(val):,}".replace(",", ".")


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
    f_title = _load_ttf_font("bold", 34)
    f_badge = _load_ttf_font("bold", 24)
    badge_txt = _fit_text(draw, mode_badge or "SANAL İŞLEM", f_badge, 260)
    bw = _text_width(draw, badge_txt, f_badge) + 28
    bh = _text_height(draw, badge_txt, f_badge) + 16
    badge_x0 = width - 36 - bw
    draw.rounded_rectangle(
        (badge_x0, 22, width - 36, 22 + bh),
        radius=12,
        fill=BG_TILE,
        outline=BORDER,
        width=2,
    )
    draw.text((badge_x0 + 14, 28), badge_txt, fill=TEXT_MUTED, font=f_badge)

    max_title_w = max(120, badge_x0 - 36 - 20)
    title_txt = _fit_text(draw, title, f_title, max_title_w)
    draw.text((36, 24), title_txt, fill=BRAND_TEAL, font=f_title)


# ---------------------------------------------------------------------------
# Geriye dönük uyumluluk için stdlib yardımcı (yeni grafikler tarafından KULLANILMAZ)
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
    vals = _clean_r_series(r_values)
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


def _compute_cum_peak_dd(vals: Sequence[float]) -> tuple[list[float], list[float], list[float], float]:
    """Kümülatif R, zirve (high-water mark), underwater drawdown ve worst max_dd döndürür."""
    cum: list[float] = [0.0]
    peaks: list[float] = [0.0]
    dds: list[float] = [0.0]
    acc = 0.0
    peak = 0.0
    worst_dd = 0.0
    for v in vals:
        acc += v
        if acc > peak:
            peak = acc
        dd = acc - peak
        if dd < worst_dd:
            worst_dd = dd
        cum.append(acc)
        peaks.append(peak)
        dds.append(dd)
    return cum, peaks, dds, worst_dd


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
    vals = _clean_r_series(r_values)
    pd_map = perf_data if isinstance(perf_data, Mapping) else {}
    n_reported = int(pd_map.get("n", 0) or 0)
    n = n_reported if n_reported > 0 else len(vals)

    tot_r = _finite_float(pd_map.get("total_r"))
    if tot_r is None and vals:
        tot_r = math.fsum(vals)

    avg_r = _finite_float(pd_map.get("avg_r"))
    if avg_r is None and tot_r is not None and n > 0:
        avg_r = tot_r / n

    wr = _finite_float(pd_map.get("win_rate"))
    if wr is None and vals:
        wr = (sum(1 for v in vals if v > 0.0) / len(vals)) * 100.0

    max_dd_r = _finite_float(pd_map.get("max_dd_r"))
    if max_dd_r is None and vals:
        _, _, _, max_dd_r = _compute_cum_peak_dd(vals)

    sc: int | None = strategy_count if (isinstance(strategy_count, int) and strategy_count > 0) else None
    if sc is None:
        raw_sc = pd_map.get("strategy_count")
        if isinstance(raw_sc, int) and raw_sc > 0:
            sc = raw_sc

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

    if tot_r is not None and n > 0:
        hero_text = f"{_fmt_tr_num(tot_r, 2, signed=True)} R"
    else:
        hero_text = "Veri yok"

    last_cum_r = math.fsum(vals) if vals else (tot_r if tot_r is not None and n > 0 else None)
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
        "total_r": tot_r if n > 0 else None,
        "avg_r": avg_r if n > 0 else None,
        "max_dd_r": max_dd_r if n > 0 else None,
        "low_sample": 0 < n < MIN_SAMPLE_WARN,
        "win_rate": wr if n > 0 else None,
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


def _draw_dashed_polyline(
    draw: Any,
    pts: Sequence[tuple[float, float]],
    color: tuple[int, int, int],
    width: int = 2,
    dash_px: float = 10.0,
    gap_px: float = 8.0,
) -> None:
    """Kesikli çizgi (zirve / high-water mark için)."""
    if len(pts) < 2:
        return
    draw_on = True
    rem = dash_px
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        seg_len = math.hypot(x1 - x0, y1 - y0)
        if seg_len < 1e-6:
            continue
        ux = (x1 - x0) / seg_len
        uy = (y1 - y0) / seg_len
        pos = 0.0
        while pos < seg_len:
            step = min(rem, seg_len - pos)
            nx0 = x0 + ux * pos
            ny0 = y0 + uy * pos
            nx1 = x0 + ux * (pos + step)
            ny1 = y0 + uy * (pos + step)
            if draw_on:
                draw.line((nx0, ny0, nx1, ny1), fill=color, width=width)
            pos += step
            rem -= step
            if rem <= 1e-6:
                draw_on = not draw_on
                rem = dash_px if draw_on else gap_px


def _draw_kpi_strip(
    draw: Any,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    *,
    net_r: float | None,
    avg_r: float | None,
    max_dd_r: float | None,
    n: int,
) -> None:
    """Üst KPI şeridi: Net R | Ort. R | Max DD | İşlem (n < 30 uyarılı). Tüm fontlar >= 24px."""
    f_lbl = _load_ttf_font("regular", 24)
    f_val = _load_ttf_font("bold", 34)
    f_sub = _load_ttf_font("bold", 24)

    gap = 14
    box_w = (x1 - x0 - 3 * gap) // 4

    if n > 0 and net_r is not None:
        net_txt = f"{_fmt_tr_num(net_r, 2, signed=True)} R"
        net_col = PROFIT_GREEN if net_r > 0 else (LOSS_CORAL if net_r < 0 else TEXT_MAIN)
    else:
        net_txt = "Veri yok"
        net_col = TEXT_MUTED

    if n > 0 and avg_r is not None:
        avg_txt = f"{_fmt_tr_num(avg_r, 2, signed=True)} R"
        avg_col = PROFIT_GREEN if avg_r > 0 else (LOSS_CORAL if avg_r < 0 else TEXT_MAIN)
    else:
        avg_txt = "—"
        avg_col = TEXT_MUTED

    if n > 0 and max_dd_r is not None:
        dd_txt = f"{_fmt_tr_num(max_dd_r, 2)} R"
        dd_col = LOSS_CORAL if max_dd_r < 0 else TEXT_MAIN
    else:
        dd_txt = "—"
        dd_col = TEXT_MUTED

    n_txt = _fmt_tr_int(n)
    if 0 < n < MIN_SAMPLE_WARN:
        n_sub = "⚠ n<30"
        n_col = WARN_AMBER
    elif n == 0:
        n_sub = "Veri yok"
        n_col = TEXT_MUTED
    else:
        n_sub = "işlem"
        n_col = ACCENT_TEAL

    items = (
        ("Net R", net_txt, net_col, None),
        ("Ort. R", avg_txt, avg_col, None),
        ("Max DD", dd_txt, dd_col, None),
        ("İşlem (n)", n_txt, TEXT_MAIN, (n_sub, n_col)),
    )
    for idx, (lbl, val, col, badge) in enumerate(items):
        bx0 = x0 + idx * (box_w + gap)
        bx1 = bx0 + box_w if idx < 3 else x1
        outline_col = WARN_AMBER if (idx == 3 and 0 < n < MIN_SAMPLE_WARN) else BORDER
        draw.rounded_rectangle((bx0, y0, bx1, y1), radius=16, fill=BG_TILE, outline=outline_col, width=2)
        inner_w = max(40, (bx1 - bx0) - 24)
        draw.text((bx0 + 14, y0 + 12), _fit_text(draw, lbl, f_lbl, inner_w), fill=TEXT_MUTED, font=f_lbl)
        if badge is not None:
            sub_txt, sub_col = badge
            val_fit = _fit_text(draw, val, f_val, inner_w)
            draw.text((bx0 + 14, y0 + 44), val_fit, fill=col, font=f_val)
            vw = _text_width(draw, val_fit, f_val)
            rem_w = inner_w - vw - 8
            if rem_w >= 48:
                draw.text((bx0 + 14 + vw + 8, y0 + 52), _fit_text(draw, sub_txt, f_sub, rem_w), fill=sub_col, font=f_sub)
        else:
            draw.text((bx0 + 14, y0 + 44), _fit_text(draw, val, f_val, inner_w), fill=col, font=f_val)


def _draw_curve_and_drawdown_panel(
    img: Any,
    plot_box: tuple[int, int, int, int],
    r_values: Sequence[float],
) -> None:
    """Üst %65 Kümülatif R eğrisi + zirve çizgisi, Alt %35 kırmızı Underwater Drawdown bandı."""
    x0, y0, x1, y1 = plot_box
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(plot_box, radius=18, fill=BG_CARD, outline=BORDER, width=2)

    vals = _clean_r_series(r_values)
    if not vals:
        return

    cum, peaks, dds, worst_dd = _compute_cum_peak_dd(vals)
    total_pts = len(cum)
    ds_cum = _downsample_minmax(cum, DOWNSAMPLE_MAX_POINTS)
    ds_peak = _downsample_minmax(peaks, DOWNSAMPLE_MAX_POINTS)
    ds_dd = _downsample_minmax(dds, DOWNSAMPLE_MAX_POINTS)

    f_hdr = _load_ttf_font("bold", 26)
    f_axis = _load_ttf_font("bold", 24)
    f_pill = _load_ttf_font("bold", 25)

    line_col = PROFIT_GREEN if cum[-1] > 0.0 else (LOSS_CORAL if cum[-1] < 0.0 else ACCENT_TEAL)

    # Panel üst başlığı + Son değer rozeti
    last_lbl = f"Son: {_fmt_tr_num(cum[-1], 2, signed=True)} R"
    pw_txt = _text_width(draw, last_lbl, f_pill)
    ph_txt = _text_height(draw, last_lbl, f_pill)
    pill_x1 = x1 - 20
    pill_x0 = pill_x1 - pw_txt - 26
    pill_y0 = y0 + 12
    pill_y1 = pill_y0 + ph_txt + 16
    draw.rounded_rectangle(
        (pill_x0, pill_y0, pill_x1, pill_y1),
        radius=12,
        fill=BG_TILE,
        outline=line_col,
        width=2,
    )
    draw.text((pill_x0 + 13, pill_y0 + 7), last_lbl, fill=line_col, font=f_pill)

    hdr_max_w = max(100, pill_x0 - (x0 + 22) - 14)
    draw.text(
        (x0 + 22, y0 + 18),
        _fit_text(draw, "Kümülatif R ve Zirveden Düşüş (DD)", f_hdr, hdr_max_w),
        fill=TEXT_MAIN,
        font=f_hdr,
    )

    # Çizim alanı: üst %65 eğri, arada 20px boşluk, alt %35 drawdown
    pad_l, pad_r = 140, 28
    top_start = y0 + 68
    bot_end = y1 - 46
    avail_h = max(160, bot_end - top_start)
    gap_bands = 20
    usable_h = avail_h - gap_bands
    eq_h = int(usable_h * 0.65)
    dd_h = max(64, usable_h - eq_h)

    px0 = x0 + pad_l
    px1 = x1 - pad_r
    pw = max(1, px1 - px0)

    eq_y0 = top_start
    eq_y1 = eq_y0 + eq_h
    dd_y0 = eq_y1 + gap_bands
    dd_y1 = dd_y0 + dd_h

    # --- ÜST BAND: KÜMÜLATİF R + ZİRVE ÇİZGİSİ ---
    lo = min(min(cum), 0.0)
    hi = max(max(cum), 0.0)
    span_raw = hi - lo
    margin = max(span_raw * 0.14, 0.35)
    lo -= margin
    hi += margin
    span = max(hi - lo, 0.5)

    denom_x = max(1, total_pts - 1)

    def to_eq_xy(idx: int, val: float) -> tuple[float, float]:
        x = px0 + (idx / denom_x) * pw
        y = eq_y0 + ((hi - val) / span) * eq_h
        return x, y

    # Y-ekseni (3 temiz seviye)
    last_gy: float | None = None
    for step in range(3):
        val = hi - (hi - lo) * (step / 2.0)
        _, gy = to_eq_xy(0, val)
        if last_gy is not None and abs(gy - last_gy) < 38:
            continue
        last_gy = gy
        draw.line((px0, gy, px1, gy), fill=GRID_LINE, width=1)
        lbl = _fit_text(draw, f"{_fmt_tr_num(val, 1, signed=True)}R", f_axis, pad_l - 18)
        tw = _text_width(draw, lbl, f_axis)
        th = _text_height(draw, lbl, f_axis)
        draw.text((px0 - 12 - tw, gy - th / 2 - 2), lbl, fill=TEXT_MUTED, font=f_axis)

    _, y_zero = to_eq_xy(0, 0.0)
    if eq_y0 <= y_zero <= eq_y1:
        draw.line((px0, y_zero, px1, y_zero), fill=ZERO_LINE, width=2)

    eq_pts = [to_eq_xy(idx, val) for idx, val in ds_cum]
    peak_pts = [to_eq_xy(idx, val) for idx, val in ds_peak]

    # Yarı saydam dolgu
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    base_y = min(max(y_zero, eq_y0), eq_y1)
    poly_eq = [(eq_pts[0][0], base_y)] + eq_pts + [(eq_pts[-1][0], base_y)]
    odraw.polygon(poly_eq, fill=(line_col[0], line_col[1], line_col[2], 42))

    # --- ALT BAND: UNDERWATER DRAWDOWN ---
    dd_floor = min(worst_dd * 1.18, -0.5) if worst_dd < 0 else -1.0
    dd_span = max(abs(dd_floor), 0.5)

    def to_dd_xy(idx: int, val: float) -> tuple[float, float]:
        x = px0 + (idx / denom_x) * pw
        clamped = min(0.0, max(dd_floor, val))
        y = dd_y0 + (abs(clamped) / dd_span) * dd_h
        return x, y

    dd_pts = [to_dd_xy(idx, val) for idx, val in ds_dd]
    poly_dd = [(dd_pts[0][0], float(dd_y0))] + dd_pts + [(dd_pts[-1][0], float(dd_y0))]
    odraw.polygon(poly_dd, fill=(DD_RED[0], DD_RED[1], DD_RED[2], 74))

    img.paste(Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB"))
    draw = ImageDraw.Draw(img)

    # Zirve çizgisi (kesikli)
    _draw_dashed_polyline(draw, peak_pts, PEAK_LINE, width=2, dash_px=10.0, gap_px=8.0)

    # Kümülatif R ana çizgisi
    for i in range(len(eq_pts) - 1):
        draw.line((eq_pts[i][0], eq_pts[i][1], eq_pts[i + 1][0], eq_pts[i + 1][1]), fill=line_col, width=5)

    if len(vals) == 1:
        sx, sy = eq_pts[0]
        draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=TEXT_MUTED, outline=BG_CARD, width=2)
    lx, ly = eq_pts[-1]
    draw.ellipse((lx - 9, ly - 9, lx + 9, ly + 9), fill=line_col, outline=TEXT_MAIN, width=3)

    # Alt band ayırıcı ve çizgileri
    draw.line((px0, dd_y0, px1, dd_y0), fill=ZERO_LINE, width=2)
    draw.line((px0, dd_y1, px1, dd_y1), fill=GRID_LINE, width=1)
    for i in range(len(dd_pts) - 1):
        draw.line((dd_pts[i][0], dd_pts[i][1], dd_pts[i + 1][0], dd_pts[i + 1][1]), fill=DD_RED, width=3)

    # Drawdown Y ekseni etiketleri (0R ve en derin DD)
    lbl_dd0 = "DD 0R"
    draw.text((px0 - 12 - _text_width(draw, lbl_dd0, f_axis), dd_y0 - 10), lbl_dd0, fill=TEXT_MUTED, font=f_axis)
    lbl_dd_lo = _fit_text(draw, f"{_fmt_tr_num(dd_floor, 1)}R", f_axis, pad_l - 18)
    draw.text(
        (px0 - 12 - _text_width(draw, lbl_dd_lo, f_axis), dd_y1 - _text_height(draw, lbl_dd_lo, f_axis)),
        lbl_dd_lo,
        fill=DD_RED,
        font=f_axis,
    )

    # En derin DD noktası işareti
    if worst_dd < 0:
        min_dd_idx = min(range(len(dds)), key=lambda idx: dds[idx])
        dx, dy = to_dd_xy(min_dd_idx, dds[min_dd_idx])
        draw.ellipse((dx - 6, dy - 6, dx + 6, dy + 6), fill=DD_RED, outline=TEXT_MAIN, width=2)

    # X-ekseni etiketleri
    n_trades = len(vals)
    y_lbl = dd_y1 + 10
    draw.text((px0, y_lbl), "0", fill=TEXT_MUTED, font=f_axis)
    if n_trades >= 4:
        mid_lbl = f"#{_fmt_tr_int(n_trades // 2)}"
        mw = _text_width(draw, mid_lbl, f_axis)
        draw.text((px0 + pw / 2 - mw / 2, y_lbl), mid_lbl, fill=TEXT_MUTED, font=f_axis)
    end_lbl = f"#{_fmt_tr_int(n_trades)} işlem"
    ew = _text_width(draw, end_lbl, f_axis)
    draw.text((px1 - ew, y_lbl), end_lbl, fill=TEXT_MUTED, font=f_axis)


# ---------------------------------------------------------------------------
# GRAFİK 1A) Performans Kartı — Kümülatif R + Underwater Drawdown Alt Bandı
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
    """Grafik 1: Kümülatif R + Underwater Drawdown alt bandı (360px mobilde okunur)."""
    if not _can_render_png():
        return None

    vals = _clean_r_series(r_values)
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
    trunc_h = 58 if trunc_txt else 0
    curve_h = 490 if has_curve else 156
    height = 286 + trunc_h + curve_h + 24

    img = _make_gradient_canvas(width, height)
    draw = ImageDraw.Draw(img)

    _draw_brand_bar(draw, width, f"{title or 'Performans'} · {meta['period_label']}", mode_badge)

    f_scope = _load_ttf_font("bold", 26)
    f_sub = _load_ttf_font("regular", 24)
    scope_line = _fit_text(draw, f"{meta['date_range_text']} · {meta['scope_text']}", f_scope, width - 72)
    draw.text((36, 78), scope_line, fill=TEXT_MAIN, font=f_scope)
    draw.text((36, 114), _fit_text(draw, meta["unit_note"], f_sub, width - 72), fill=TEXT_MUTED, font=f_sub)

    _draw_kpi_strip(
        draw,
        36,
        156,
        width - 36,
        262,
        net_r=meta["total_r"],
        avg_r=meta["avg_r"],
        max_dd_r=meta["max_dd_r"],
        n=int(meta["n"]),
    )

    y_cursor = 278
    if trunc_txt:
        draw.rounded_rectangle(
            (36, y_cursor, width - 36, y_cursor + 46),
            radius=12,
            fill=BG_TILE,
            outline=WARN_AMBER,
            width=2,
        )
        f_warn = _load_ttf_font("bold", 24)
        draw.text((52, y_cursor + 9), _fit_text(draw, trunc_txt, f_warn, width - 104), fill=WARN_AMBER, font=f_warn)
        y_cursor += trunc_h

    if has_curve:
        _draw_curve_and_drawdown_panel(img, (36, y_cursor, width - 36, height - 24), vals)
    else:
        draw.rounded_rectangle(
            (36, y_cursor, width - 36, height - 24),
            radius=18,
            fill=BG_CARD,
            outline=BORDER,
            width=2,
        )
        f_empty = _load_ttf_font("bold", 28)
        f_empty_sub = _load_ttf_font("regular", 24)
        draw.text(
            (60, y_cursor + 34),
            _fit_text(draw, "Bu dönem için kapanan işlem verisi yok", f_empty, width - 120),
            fill=TEXT_MAIN,
            font=f_empty,
        )
        draw.text(
            (60, y_cursor + 82),
            _fit_text(draw, "Kümülatif R ve drawdown eğrisi ilk kapanan işlemle çizilir.", f_empty_sub, width - 120),
            fill=TEXT_MUTED,
            font=f_empty_sub,
        )

    draw = ImageDraw.Draw(img)
    draw.line((0, height - 2, width, height - 2), fill=BORDER, width=2)
    return _png_bytes(img)


# ---------------------------------------------------------------------------
# GRAFİK 1B) Tekil Strateji Kartı — Tam r_series + Underwater Drawdown
# ---------------------------------------------------------------------------
def _extract_strategy_r_series(det: Mapping[str, Any]) -> list[float]:
    """Tekil strateji için tam kronolojik r_series çıkarır (50-işlem kesintisi yok)."""
    raw_series = det.get("r_series")
    if isinstance(raw_series, Sequence) and not isinstance(raw_series, (str, bytes)):
        cleaned = _clean_r_series(raw_series)
        if cleaned:
            return cleaned
    closed_list = list(det.get("closed_trades") or [])
    out: list[float] = []
    for t in reversed(closed_list):
        if not isinstance(t, Mapping):
            continue
        rv = t.get("net_r") if t.get("net_r") is not None else t.get("r_multiple")
        fv = _finite_float(rv)
        if fv is not None:
            out.append(fv)
    return out


def render_strategy_card_png(
    tier_name: str,
    sid: str,
    det: Mapping[str, Any],
    *,
    mode_badge: str = "SANAL İŞLEM",
    width: int = 960,
) -> bytes | None:
    """Grafik 1 (Tekil Strateji): Tam r_series ile Kümülatif R + Drawdown alt bandı."""
    if not _can_render_png():
        return None

    r_vals = _extract_strategy_r_series(det)
    op_cnt = int(det.get("open", 0) or 0)
    cl_cnt = int(det.get("closed", 0) or 0)
    n = cl_cnt if cl_cnt > 0 else len(r_vals)

    net_r = _finite_float(det.get("net_r"))
    if n == 0:
        net_r = None
    elif r_vals and len(r_vals) == n:
        # Eğrinin son noktasıyla Hero Net R birebir tutarlı olur
        net_r = math.fsum(r_vals)
    elif net_r is None and r_vals:
        net_r = math.fsum(r_vals)

    avg_r = _finite_float(det.get("avg_r"))
    if n == 0:
        avg_r = None
    elif avg_r is None and net_r is not None and n > 0:
        avg_r = net_r / n

    max_dd_r = _finite_float(det.get("max_dd_r"))
    if n == 0:
        max_dd_r = None
    elif max_dd_r is None and r_vals:
        _, _, _, max_dd_r = _compute_cum_peak_dd(r_vals)

    wr = _finite_float(det.get("win_rate"))
    if wr is None and r_vals:
        wr = (sum(1 for v in r_vals if v > 0.0) / len(r_vals)) * 100.0

    has_curve = len(r_vals) >= 1
    curve_h = 490 if has_curve else 156
    height = 286 + curve_h + 24

    img = _make_gradient_canvas(width, height)
    draw = ImageDraw.Draw(img)
    _draw_brand_bar(draw, width, f"{sid} · {tier_name}", mode_badge)

    f_scope = _load_ttf_font("bold", 26)
    f_sub = _load_ttf_font("regular", 24)
    wr_txt = f"Başarı %{_fmt_tr_num(wr, 1)}" if (wr is not None and n > 0) else "Başarı: Veri yok"
    info_line = f"Açık: {_fmt_tr_int(op_cnt)} · Kapanan: {_fmt_tr_int(n)} · {wr_txt}"
    draw.text((36, 78), _fit_text(draw, info_line, f_scope, width - 72), fill=TEXT_MAIN, font=f_scope)
    draw.text(
        (36, 114),
        _fit_text(draw, "Risk birimi (R) · Tüm kapanan işlemler dahil", f_sub, width - 72),
        fill=TEXT_MUTED,
        font=f_sub,
    )

    _draw_kpi_strip(
        draw,
        36,
        156,
        width - 36,
        262,
        net_r=net_r,
        avg_r=avg_r,
        max_dd_r=max_dd_r,
        n=n,
    )

    y_cursor = 278
    if has_curve:
        _draw_curve_and_drawdown_panel(img, (36, y_cursor, width - 36, height - 24), r_vals)
    else:
        draw.rounded_rectangle(
            (36, y_cursor, width - 36, height - 24),
            radius=18,
            fill=BG_CARD,
            outline=BORDER,
            width=2,
        )
        f_empty = _load_ttf_font("bold", 28)
        f_empty_sub = _load_ttf_font("regular", 24)
        draw.text(
            (60, y_cursor + 34),
            _fit_text(draw, "Veri yok — henüz kapanan işlem kaydı bulunmuyor", f_empty, width - 120),
            fill=TEXT_MAIN,
            font=f_empty,
        )
        draw.text(
            (60, y_cursor + 82),
            _fit_text(draw, "İlk kapanan işlemle kümülatif R ve drawdown grafiği çizilir.", f_empty_sub, width - 120),
            fill=TEXT_MUTED,
            font=f_empty_sub,
        )

    draw = ImageDraw.Draw(img)
    draw.line((0, height - 2, width, height - 2), fill=BORDER, width=2)
    return _png_bytes(img)


# ---------------------------------------------------------------------------
# GRAFİK 2) 32 Strateji Karşılaştırma Grafiği ("Eleme Panosu")
# ---------------------------------------------------------------------------
def render_strategy_ranking_png(
    strategy_details: Mapping[str, Mapping[str, Any]],
    *,
    strategy_ids: Sequence[str] | None = None,
    display_names: Mapping[str, str] | None = None,
    top_n: int = 8,
    bottom_n: int = 4,
    mode_badge: str = "SANAL İŞLEM",
    width: int = 960,
) -> bytes | None:
    """Grafik 2: 32 Strateji Karşılaştırma Grafiği (En İyi 8 + En Kötü 4 yatay diverging bar)."""
    if not _can_render_png():
        return None
    if not isinstance(strategy_details, Mapping):
        return None

    dn = display_names if isinstance(display_names, Mapping) else {}
    raw_keys = list(strategy_ids) if strategy_ids is not None else list(strategy_details.keys())

    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_sid in raw_keys:
        sid = str(raw_sid or "").strip().upper()
        if not sid or sid in seen:
            continue
        seen.add(sid)
        det = strategy_details.get(sid) or strategy_details.get(raw_sid)
        if not isinstance(det, Mapping):
            continue
        cl = int(det.get("closed", 0) or 0)
        r_vals = _extract_strategy_r_series(det)
        n = cl if cl > 0 else len(r_vals)
        if n <= 0:
            continue
        net_r = _finite_float(det.get("net_r"))
        if net_r is None and r_vals:
            net_r = math.fsum(r_vals)
        if net_r is None:
            continue
        dd_r = _finite_float(det.get("max_dd_r"))
        if dd_r is None and r_vals:
            _, _, _, dd_r = _compute_cum_peak_dd(r_vals)
        label = str(dn.get(sid) or sid).strip() or sid
        entries.append(
            {
                "sid": sid,
                "label": label,
                "net_r": net_r,
                "n": n,
                "dd_r": dd_r,
                "low_sample": n < MIN_SAMPLE_WARN,
            }
        )

    if not entries:
        return None

    entries.sort(key=lambda e: (e["net_r"], e["n"]), reverse=True)
    total_active = len(entries)
    hidden_middle = 0
    if total_active <= top_n + bottom_n:
        display_rows: list[dict[str, Any] | None] = list(entries)
    else:
        top_part = entries[:top_n]
        bot_part = entries[-bottom_n:] if bottom_n > 0 else []
        hidden_middle = total_active - len(top_part) - len(bot_part)
        display_rows = list(top_part) + [None] + list(bot_part)

    row_h = 54
    sep_h = 40
    header_h = 128
    footer_h = 56
    rows_total_h = sum(sep_h if r is None else row_h for r in display_rows)
    height = header_h + rows_total_h + footer_h + 24

    img = _make_gradient_canvas(width, height)
    draw = ImageDraw.Draw(img)
    _draw_brand_bar(draw, width, "Eleme Panosu · Strateji Sıralaması", mode_badge)

    f_sub = _load_ttf_font("regular", 24)
    f_row = _load_ttf_font("bold", 24)
    f_stat = _load_ttf_font("bold", 24)
    f_sep = _load_ttf_font("bold", 24)

    sub_txt = f"{_fmt_tr_int(total_active)} aktif strateji (kapanan işlemli) · En iyi {min(top_n, total_active)}"
    if hidden_middle > 0:
        sub_txt += f" / En kötü {bottom_n}"
    draw.text((36, 78), _fit_text(draw, sub_txt, f_sub, width - 72), fill=TEXT_MUTED, font=f_sub)

    # Sütun yerleşimi (960px genişlik)
    # Sol etiket: 36..210 (174px) | Diverging bar: 220..590 (370px) | Sağ istatistik: 604..924 (320px)
    lbl_x0, lbl_w = 36, 174
    bar_x0, bar_x1 = 220, 590
    bar_w = bar_x1 - bar_x0
    stat_x0, stat_w = 604, width - 36 - 604

    vals_shown = [r["net_r"] for r in display_rows if r is not None]
    min_v = min(min(vals_shown), 0.0)
    max_v = max(max(vals_shown), 0.0)
    span = max(max_v - min_v, 1.0)
    zero_x = bar_x0 + int(round((0.0 - min_v) / span * bar_w))
    zero_x = max(bar_x0 + 8, min(bar_x1 - 8, zero_x))

    # Panel kutusu
    panel_y0 = header_h - 10
    panel_y1 = header_h + rows_total_h + 8
    draw.rounded_rectangle((24, panel_y0, width - 24, panel_y1), radius=18, fill=BG_CARD, outline=BORDER, width=2)
    # Sıfır ekseni çizgisi
    draw.line((zero_x, panel_y0 + 10, zero_x, panel_y1 - 10), fill=ZERO_LINE, width=2)

    y_cur = header_h
    for item in display_rows:
        if item is None:
            sep_txt = f"···  {_fmt_tr_int(hidden_middle)} strateji ortada  ···"
            sw = _text_width(draw, sep_txt, f_sep)
            draw.text((bar_x0 + (bar_w - sw) // 2, y_cur + 6), sep_txt, fill=TEXT_MUTED, font=f_sep)
            y_cur += sep_h
            continue

        is_low = bool(item["low_sample"])
        val = float(item["net_r"])
        n_val = int(item["n"])
        dd_val = item["dd_r"]

        lbl_col = TEXT_MUTED if is_low else TEXT_MAIN
        draw.text((lbl_x0, y_cur + 12), _fit_text(draw, item["label"], f_row, lbl_w), fill=lbl_col, font=f_row)

        # Arka track
        by0 = y_cur + 12
        by1 = y_cur + 40
        draw.rounded_rectangle((bar_x0, by0, bar_x1, by1), radius=7, fill=BAR_TRACK)

        # Diverging bar
        if val >= 0:
            col = PROFIT_MUTED if is_low else PROFIT_GREEN
            bx1 = bar_x0 + int(round((val - min_v) / span * bar_w))
            bx1 = max(zero_x + 4, min(bar_x1, bx1))
            draw.rounded_rectangle((zero_x, by0, bx1, by1), radius=6, fill=col)
        else:
            col = LOSS_MUTED if is_low else LOSS_CORAL
            bx0 = bar_x0 + int(round((val - min_v) / span * bar_w))
            bx0 = min(zero_x - 4, max(bar_x0, bx0))
            draw.rounded_rectangle((bx0, by0, zero_x, by1), radius=6, fill=col)

        # Sağ istatistik: Net R · n · DD
        r_str = f"{_fmt_tr_num(val, 1, signed=True)}R"
        n_str = f"n={n_val}*" if is_low else f"n={n_val}"
        dd_str = f"DD {_fmt_tr_num(dd_val, 1)}R" if isinstance(dd_val, (int, float)) else "DD —"
        stat_txt = f"{r_str} · {n_str} · {dd_str}"
        stat_col = WARN_AMBER if is_low else (PROFIT_GREEN if val > 0 else (LOSS_CORAL if val < 0 else TEXT_MAIN))
        draw.text((stat_x0, y_cur + 12), _fit_text(draw, stat_txt, f_stat, stat_w), fill=stat_col, font=f_stat)

        y_cur += row_h

    # Alt not
    foot_txt = "* Soluk çubuklar: n < 30 (erken örneklem) · Risk birimi (R)"
    draw.text((36, height - 42), _fit_text(draw, foot_txt, f_sub, width - 72), fill=TEXT_MUTED, font=f_sub)
    draw.line((0, height - 2, width, height - 2), fill=BORDER, width=2)
    return _png_bytes(img)


# ---------------------------------------------------------------------------
# GRAFİK 3) 4 Piyasa Katkı Grafiği (SIFIR regex — yapısal market_details)
# ---------------------------------------------------------------------------
def _market_freshness_badge_structured(
    mkt: str,
    market_details: Mapping[str, Mapping[str, Any]] | None,
    market_targets: Mapping[str, int] | None,
    market_connected: Mapping[str, bool] | None,
) -> tuple[str, tuple[int, int, int]]:
    """Yapısal market_details üzerinden tazelik rozeti üretir (SIFIR regex)."""
    det = market_details.get(mkt) if isinstance(market_details, Mapping) else None
    tgt_fallback = int((market_targets or {}).get(mkt, 0) or 0)
    conn_fallback = bool((market_connected or {}).get(mkt))

    if isinstance(det, Mapping):
        tgt = int(det.get("target_count", tgt_fallback) or 0)
        fc = det.get("fresh_count")
        verified = bool(det.get("freshness_verified", False))
        st = str(det.get("status") or "").strip().lower()
        is_outdated = bool(det.get("is_outdated_copy", False))

        if is_outdated:
            return (f"ESKİ 0/{tgt}" if tgt > 0 else "ESKİ"), LOSS_CORAL
        if st in ("stale_or_delayed", "no_bars"):
            return (f"GECİKMİŞ {fc if isinstance(fc, int) else 0}/{tgt}" if tgt > 0 else "GECİKMİŞ"), LOSS_CORAL
        if verified and isinstance(fc, int):
            if fc == 0:
                return (f"0/{tgt} KAPALI" if tgt > 0 else "KAPALI"), LOSS_CORAL
            if tgt > 0 and fc < tgt:
                return f"{fc}/{tgt} EKSİK", WARN_AMBER
            return (f"{fc}/{tgt} GÜNCEL" if tgt > 0 else "GÜNCEL"), PROFIT_GREEN
        if st in ("legacy_unverified", "unverified"):
            return "DOĞRULANAMADI", WARN_AMBER
        if st == "disconnected":
            return "BAĞLI DEĞİL", LOSS_CORAL

    if tgt_fallback <= 0 and not conn_fallback:
        return "BELİRSİZ", WARN_AMBER
    if conn_fallback:
        return (f"{tgt_fallback}/{tgt_fallback} GÜNCEL" if tgt_fallback > 0 else "GÜNCEL"), PROFIT_GREEN
    return (f"0/{tgt_fallback} KAPALI" if tgt_fallback > 0 else "KAPALI"), LOSS_CORAL


def render_market_contribution_png(
    by_market: Mapping[str, Mapping[str, Any]] | None,
    market_details: Mapping[str, Mapping[str, Any]] | None = None,
    *,
    market_targets: Mapping[str, int] | None = None,
    market_connected: Mapping[str, bool] | None = None,
    period_label: str = "Tüm dönem",
    mode_badge: str = "SANAL İŞLEM",
    width: int = 960,
) -> bytes | None:
    """Grafik 3: 4 Piyasa Katkı Grafiği (Kripto 4H / ABD 1D / BIST 1D / Emtia 1D)."""
    if not _can_render_png():
        return None

    markets_spec = (
        ("crypto", "Kripto (4H)"),
        ("us", "ABD (1D)"),
        ("bist", "BIST (1D)"),
        ("commodity", "Emtia (1D)"),
    )
    bm = by_market if isinstance(by_market, Mapping) else {}

    rows_data: list[dict[str, Any]] = []
    total_r = 0.0
    total_n = 0
    for key, label in markets_spec:
        blk = bm.get(key) if isinstance(bm.get(key), Mapping) else {}
        n_val = int(blk.get("n", 0) or 0)
        rv = _finite_float(blk.get("total_r"))
        if n_val <= 0:
            rv = None
        else:
            total_n += n_val
            if rv is not None:
                total_r += rv
        badge_txt, badge_col = _market_freshness_badge_structured(
            key, market_details, market_targets, market_connected
        )
        rows_data.append(
            {
                "key": key,
                "label": label,
                "n": n_val,
                "total_r": rv,
                "badge_txt": badge_txt,
                "badge_col": badge_col,
            }
        )

    card_h = 112
    gap_y = 16
    top_y = 148
    height = top_y + len(rows_data) * card_h + (len(rows_data) - 1) * gap_y + 68

    img = _make_gradient_canvas(width, height)
    draw = ImageDraw.Draw(img)
    _draw_brand_bar(draw, width, f"4 Piyasa Katkısı · {period_label}", mode_badge)

    f_sum = _load_ttf_font("bold", 26)
    f_name = _load_ttf_font("bold", 28)
    f_badge = _load_ttf_font("bold", 24)
    f_val = _load_ttf_font("bold", 28)
    f_sub = _load_ttf_font("regular", 24)

    if total_n > 0:
        sum_txt = f"Toplam: {_fmt_tr_num(total_r, 2, signed=True)} R · {_fmt_tr_int(total_n)} kapanan işlem"
        sum_col = PROFIT_GREEN if total_r > 0 else (LOSS_CORAL if total_r < 0 else TEXT_MAIN)
    else:
        sum_txt = "Bu dönemde kapanan işlem yok · Yalnız piyasa tazeliği gösteriliyor"
        sum_col = TEXT_MUTED
    draw.text((36, 82), _fit_text(draw, sum_txt, f_sum, width - 72), fill=sum_col, font=f_sum)

    # Yatay bar ölçeği
    r_vals = [float(r["total_r"]) for r in rows_data if r["total_r"] is not None]
    min_v = min(min(r_vals), 0.0) if r_vals else -1.0
    max_v = max(max(r_vals), 0.0) if r_vals else 1.0
    span = max(max_v - min_v, 1.0)

    bar_x0 = 56
    bar_x1 = width - 300
    bar_w = max(120, bar_x1 - bar_x0)
    zero_x = bar_x0 + int(round((0.0 - min_v) / span * bar_w))
    zero_x = max(bar_x0 + 8, min(bar_x1 - 8, zero_x))

    for idx, row in enumerate(rows_data):
        y0 = top_y + idx * (card_h + gap_y)
        y1 = y0 + card_h
        draw.rounded_rectangle((36, y0, width - 36, y1), radius=16, fill=BG_CARD, outline=BORDER, width=2)

        # Üst satır: Piyasa adı (sol) + Yapısal Tazelik Rozeti (sağ)
        b_txt = _fit_text(draw, row["badge_txt"], f_badge, 270)
        bw = _text_width(draw, b_txt, f_badge) + 24
        bh = _text_height(draw, b_txt, f_badge) + 12
        bx0 = width - 54 - bw
        by0 = y0 + 14
        draw.rounded_rectangle(
            (bx0, by0, width - 54, by0 + bh),
            radius=10,
            fill=BG_TILE,
            outline=row["badge_col"],
            width=2,
        )
        draw.text((bx0 + 12, by0 + 5), b_txt, fill=row["badge_col"], font=f_badge)

        name_max_w = max(100, bx0 - 56 - 16)
        draw.text((56, y0 + 16), _fit_text(draw, row["label"], f_name, name_max_w), fill=TEXT_MAIN, font=f_name)

        # Alt satır: Yatay diverging R barı + R değeri & işlem sayısı
        ry0, ry1 = y0 + 66, y0 + 94
        draw.rounded_rectangle((bar_x0, ry0, bar_x1, ry1), radius=8, fill=BAR_TRACK)
        draw.line((zero_x, ry0 - 3, zero_x, ry1 + 3), fill=ZERO_LINE, width=2)

        rv = row["total_r"]
        nv = int(row["n"])
        if rv is not None and nv > 0:
            if rv >= 0:
                col = PROFIT_GREEN
                rx1 = bar_x0 + int(round((rv - min_v) / span * bar_w))
                rx1 = max(zero_x + 4, min(bar_x1, rx1))
                draw.rounded_rectangle((zero_x, ry0, rx1, ry1), radius=7, fill=col)
            else:
                col = LOSS_CORAL
                rx0 = bar_x0 + int(round((rv - min_v) / span * bar_w))
                rx0 = min(zero_x - 4, max(bar_x0, rx0))
                draw.rounded_rectangle((rx0, ry0, zero_x, ry1), radius=7, fill=col)
            val_txt = f"{_fmt_tr_num(rv, 2, signed=True)} R ({_fmt_tr_int(nv)})"
            val_col = PROFIT_GREEN if rv > 0 else (LOSS_CORAL if rv < 0 else TEXT_MAIN)
        else:
            val_txt = "Veri yok (n=0)"
            val_col = TEXT_MUTED

        stat_x = bar_x1 + 18
        stat_max_w = width - 54 - stat_x
        draw.text((stat_x, y0 + 62), _fit_text(draw, val_txt, f_val, stat_max_w), fill=val_col, font=f_val)

    foot_txt = "Risk birimi (R) · Tazelik rozetleri yapısal takvim doğrulamasından okunur"
    draw.text((36, height - 42), _fit_text(draw, foot_txt, f_sub, width - 72), fill=TEXT_MUTED, font=f_sub)
    draw.line((0, height - 2, width, height - 2), fill=BORDER, width=2)
    return _png_bytes(img)


# ---------------------------------------------------------------------------
# Geriye dönük uyumlu fonksiyonlar (import kırılmaması için korunur;
# üretim menüleri düz HTML + yukarıdaki 3 yeni grafiği kullanır)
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
    """En az 2 kapanan işlemle mobil okunaklı kümülatif R + Drawdown PNG kartı üretir."""
    _ = height
    vals = _clean_r_series(r_values)
    if len(vals) < 2:
        return None
    if not _can_render_png():
        return None

    perf = dict(stats or {})
    if "n" not in perf:
        perf["n"] = len(vals)
    if "total_r" not in perf:
        perf["total_r"] = math.fsum(vals)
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


def render_header_banner_png(
    title: str,
    *,
    mode_badge: str = "SANAL İŞLEM",
    width: int = 960,
    height: int = 92,
) -> bytes | None:
    """Geriye dönük uyumluluk için ince başlık şeridi (üretim ekranları düz HTML kullanır)."""
    if not _can_render_png():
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
    """Geriye dönük uyumluluk için ana menü kartı (üretim ana menüsü düz HTML kullanır)."""
    _ = (closed_count, net_r, period_label)
    if not _can_render_png():
        return None
    img = _make_gradient_canvas(width, height)
    draw = ImageDraw.Draw(img)
    _draw_brand_bar(draw, width, "SG-ML-Otonom", mode_badge)

    uniq_count = unique_instruments_count if isinstance(unique_instruments_count, int) else open_count
    gap = 20
    box_w = (width - 80 - gap) // 2
    by0, by1 = 92, 248
    f_lbl = _load_ttf_font("regular", 26)
    f_num = _load_ttf_font("bold", 62)
    f_sub = _load_ttf_font("regular", 24)

    cards = (
        ("Yeni sinyal", str(signals_count), "Geçerli aktif kayıt"),
        ("Açık işlem", str(open_count), f"{uniq_count} benzersiz enstrüman"),
    )
    for idx, (lbl, val, sub) in enumerate(cards):
        bx0 = 40 + idx * (box_w + gap)
        draw.rounded_rectangle((bx0, by0, bx0 + box_w, by1), radius=18, fill=BG_TILE, outline=BORDER, width=1)
        draw.text((bx0 + 24, by0 + 16), _fit_text(draw, lbl, f_lbl, box_w - 48), fill=TEXT_MUTED, font=f_lbl)
        draw.text((bx0 + 24, by0 + 48), _fit_text(draw, val, f_num, box_w - 48), fill=TEXT_MAIN, font=f_num)
        draw.text((bx0 + 24, by0 + 118), _fit_text(draw, sub, f_sub, box_w - 48), fill=ACCENT_TEAL if idx == 1 else TEXT_MUTED, font=f_sub)

    sy0, sy1 = 268, 380
    draw.rounded_rectangle((40, sy0, width - 40, sy1), radius=18, fill=BG_TILE, outline=BORDER, width=1)
    f_st_title = _load_ttf_font("bold", 28)
    f_st_sub = _load_ttf_font("regular", 24)
    if isinstance(fresh_instruments, int) and isinstance(target_instruments, int) and target_instruments > 0:
        ratio_txt = f"Piyasa tazeliği: {fresh_instruments}/{target_instruments} enstrüman güncel"
        has_delay = bool(delayed_markets_note) or fresh_instruments < target_instruments
        title_col = WARN_AMBER if has_delay else PROFIT_GREEN
    else:
        ratio_txt = "Kapsam doğrulanamadı"
        title_col = WARN_AMBER
    sub_txt = f"Geciken / eksik: {delayed_markets_note}" if delayed_markets_note else "Gecikmiş piyasa uyarısı yok · Emir kilidi aktif"
    sub_col = LOSS_CORAL if delayed_markets_note else TEXT_MUTED
    draw.text((64, sy0 + 20), _fit_text(draw, ratio_txt, f_st_title, width - 128), fill=title_col, font=f_st_title)
    draw.text((64, sy0 + 62), _fit_text(draw, sub_txt, f_st_sub, width - 128), fill=sub_col, font=f_st_sub)
    draw.line((0, height - 2, width, height - 2), fill=BORDER, width=2)
    return _png_bytes(img)


def render_ml1_card_png(
    ml1_summary: Mapping[str, Any],
    *,
    width: int = 960,
    height: int = 440,
) -> bytes | None:
    """Geriye dönük uyumluluk için ML1 kartı (fail-closed, >= 24px font)."""
    if not _can_render_png():
        return None
    img = _make_gradient_canvas(width, height)
    draw = ImageDraw.Draw(img)
    _draw_brand_bar(draw, width, "ML1 · Model puanı", "SANAL İŞLEM")

    status = str(ml1_summary.get("status") or "Veri yok")
    samples = str(ml1_summary.get("train_samples") or "Veri yok")
    calib = str(ml1_summary.get("calibration") or "Veri yok")

    f_lbl = _load_ttf_font("regular", 24)
    f_val = _load_ttf_font("bold", 26)
    gap = 16
    bw = (width - 72 - 2 * gap) // 3
    cards = (
        ("Durum", status, PROFIT_GREEN if "Aktif" in status else WARN_AMBER),
        ("Eğitim örneği", samples, TEXT_MAIN),
        ("Kalibrasyon", calib, PROFIT_GREEN if "Geçti" in calib else (LOSS_CORAL if "Geçmedi" in calib else TEXT_MUTED)),
    )
    for idx, (lbl, val, col) in enumerate(cards):
        bx0 = 36 + idx * (bw + gap)
        draw.rounded_rectangle((bx0, 96, bx0 + bw, 196), radius=16, fill=BG_TILE, outline=BORDER, width=2)
        draw.text((bx0 + 16, 108), _fit_text(draw, lbl, f_lbl, bw - 32), fill=TEXT_MUTED, font=f_lbl)
        draw.text((bx0 + 16, 144), _fit_text(draw, val, f_val, bw - 32), fill=col, font=f_val)

    draw.rounded_rectangle((36, 214, width - 36, height - 56), radius=16, fill=BG_CARD, outline=BORDER, width=2)
    buckets = list(ml1_summary.get("buckets") or [])
    if not buckets:
        buckets = ["0,60+: Veri yok (n=0)", "0,50–0,60: Veri yok (n=0)", "< 0,50: Veri yok (n=0)"]
    y_cur = 232
    for b_line in buckets[:3]:
        draw.text((56, y_cur), _fit_text(draw, str(b_line), f_lbl, width - 112), fill=TEXT_MAIN, font=f_lbl)
        y_cur += 44

    draw.text(
        (36, height - 42),
        _fit_text(draw, "Not: ML1 skoru sıralama puanıdır; kazanma olasılığı değildir.", f_lbl, width - 72),
        fill=TEXT_MUTED,
        font=f_lbl,
    )
    draw.line((0, height - 2, width, height - 2), fill=BORDER, width=2)
    return _png_bytes(img)


def render_markets_card_png(
    market_targets: Mapping[str, int],
    market_connected: Mapping[str, bool],
    market_notes: Mapping[str, str],
    risk_pct_by_market: Mapping[str, float],
    *,
    last_scan_str: str = "",
    market_details: Mapping[str, Mapping[str, Any]] | None = None,
    by_market: Mapping[str, Mapping[str, Any]] | None = None,
    width: int = 960,
    height: int = 470,
) -> bytes | None:
    """Geriye dönük uyumluluk için piyasa kartı (yeni 4 Piyasa Katkı Grafiğine delege eder)."""
    _ = (market_notes, risk_pct_by_market, last_scan_str, height)
    return render_market_contribution_png(
        by_market=by_market,
        market_details=market_details,
        market_targets=market_targets,
        market_connected=market_connected,
        period_label="Tüm dönem",
        mode_badge="4 PİYASA",
        width=width,
    )
