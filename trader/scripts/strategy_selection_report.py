#!/usr/bin/env python3
"""Faz 5 — Bot Disi Gercek Strateji Eleme Raporu (Offline CLI).

Salt-okunur, saf Python stdlib + sqlite3 (ek paket gerektirmez).
`ledger.sqlite` icindeki `v_closed_trades` ve `decision_events` (`v_decisions`)
tablolarini salt-okunur (`mode=ro`) okuyarak 32 strateji icin istatistiksel
eleme raporu (Markdown + JSON) uretir.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sqlite3
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

DEFAULT_LEDGER = Path("/opt/trader/var/learner/ledger.sqlite")
DEFAULT_STRATEGIES = Path("config/paper_strategies.json")
MARKETS: tuple[str, ...] = ("crypto", "us", "bist", "commodity")
HIGH_CORR_THRESHOLD = 0.70
MIN_CORR_COMMON_DAYS = 3

VERDICT_CANDIDATE = "Aday"
VERDICT_WATCH = "İzlemede"
VERDICT_INSUFFICIENT = "Yetersiz Örneklem"
VERDICT_WEAK = "Zayıf"

_VERDICT_ORDER = {
    VERDICT_CANDIDATE: 0,
    VERDICT_WATCH: 1,
    VERDICT_INSUFFICIENT: 2,
    VERDICT_WEAK: 3,
}

_COMMODITY_SYMBOLS = frozenset({
    "XAUUSD", "XAGUSD", "XPTUSD", "XPDUSD",
    "WTI", "BRENT", "USOIL", "UKOIL", "NATGAS", "COPPER",
    "GC=F", "SI=F", "CL=F", "BZ=F", "NG=F", "HG=F", "PL=F", "PA=F",
    "GLD", "SLV", "USO", "UNG", "CPER",
})


def _to_float(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _round_opt(val: float | None, ndigits: int = 4) -> float | None:
    if val is None or not math.isfinite(val):
        return None
    return round(float(val), ndigits)


def _parse_json_dict(raw: Any) -> dict[str, Any]:
    if isinstance(raw, Mapping):
        return dict(raw)
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, Mapping):
                return dict(parsed)
        except ValueError:
            return {}
    return {}


def _extract_f23(features: Mapping[str, Any]) -> float | None:
    for key in ("f23", "F23"):
        if key in features:
            return _to_float(features[key])
    for k, v in features.items():
        if str(k).lower() == "f23":
            return _to_float(v)
    return None


def infer_market(pair: str, features: Mapping[str, Any] | None = None) -> str:
    """Islem cifti ve ozelliklerden piyasa sinifini (crypto/us/bist/commodity) cikarir."""
    ft = features if isinstance(features, Mapping) else {}
    explicit = str(ft.get("market") or "").strip().lower()
    if explicit in MARKETS:
        return explicit
    if explicit in ("us_equity", "us_equities", "equity_us", "stocks"):
        return "us"
    if explicit in ("commodities", "emtia"):
        return "commodity"

    pair_u = str(pair or "").strip().upper()
    inst = str(ft.get("instrument_id") or "").strip().upper()
    qcur = str(ft.get("quote_currency") or "").strip().upper()

    if inst.startswith("BIST:") or qcur == "TRY" or pair_u.endswith(".IS") or pair_u.endswith("TRY"):
        return "bist"
    if inst.startswith(("DUKASCOPY:", "OANDA:", "COMMODITY:", "GLOBAL:", "CME:", "NYMEX:", "COMEX:", "ICE:")):
        return "commodity"
    if pair_u in _COMMODITY_SYMBOLS or (":" in inst and inst.split(":", 1)[1] in _COMMODITY_SYMBOLS):
        return "commodity"
    if inst.startswith(("NASDAQ:", "NYSE:", "ARCA:", "ALPACA:", "US:")):
        return "us"
    if inst.startswith(("BINANCE:", "KUCOIN:", "OKX:", "BYBIT:", "CRYPTO:")) or pair_u.endswith(("USDT", "USDC", "BUSD")):
        return "crypto"
    if qcur == "USD" and pair_u.isalpha() and 1 <= len(pair_u) <= 5:
        return "us"
    return "crypto"


def load_strategy_catalog(strategies_path: Path | None) -> dict[str, Any]:
    """`paper_strategies.json` icinden strateji listesi, gorunen adlar ve katmanlari okur."""
    if strategies_path is None or not strategies_path.is_file():
        return {"strategies": [], "display_names": {}, "tiers_by_strategy": {}, "meta": {}}

    raw = json.loads(strategies_path.read_text(encoding="utf-8"))
    ordered: list[str] = []
    seen: set[str] = set()
    tiers_by_strategy: dict[str, str] = {}

    tiers = raw.get("tiers") if isinstance(raw.get("tiers"), Mapping) else {}
    for tier_name, tier_obj in tiers.items():
        if not isinstance(tier_obj, Mapping):
            continue
        for sid in tier_obj.get("strategies") or []:
            code = str(sid).strip().upper()
            if code and code not in seen:
                seen.add(code)
                ordered.append(code)
                tiers_by_strategy[code] = str(tier_name)

    display_names: dict[str, str] = {}
    dn_raw = raw.get("display_names")
    if isinstance(dn_raw, Mapping):
        for k, v in dn_raw.items():
            code = str(k).strip().upper()
            display_names[code] = str(v)
            if code and code not in seen:
                seen.add(code)
                ordered.append(code)
                tiers_by_strategy.setdefault(code, "unlisted")

    meta = {
        "schema": raw.get("schema"),
        "frozen_at": raw.get("frozen_at"),
        "holdout_cutoff_utc": raw.get("holdout_cutoff_utc"),
        "live_execution_disabled": raw.get("live_execution_disabled"),
    }
    return {
        "strategies": ordered,
        "display_names": display_names,
        "tiers_by_strategy": tiers_by_strategy,
        "meta": meta,
    }


def open_readonly_sqlite(db_path: Path) -> sqlite3.Connection:
    """SQLite veritabanini kesinlikle salt-okunur (`mode=ro`) kipinde acar."""
    resolved = db_path.expanduser().resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Ledger dosyasi bulunamadi: {resolved}")
    uri = f"file:{quote(str(resolved), safe='/')}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA query_only = ON;")
    return con


def _detect_decision_source(con: sqlite3.Connection) -> str | None:
    rows = con.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
    ).fetchall()
    names = {str(r[0]) for r in rows}
    for candidate in ("v_decisions", "decision_events", "decisions"):
        if candidate in names:
            return candidate
    return None


def _table_columns(con: sqlite3.Connection, name: str) -> set[str]:
    rows = con.execute(f"PRAGMA table_info({name})").fetchall()
    return {str(r["name"]) for r in rows}


def load_closed_trades_and_decisions(
    ledger_path: Path,
    *,
    bot: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, int]]]:
    """`v_closed_trades` ve `v_decisions`/`decision_events` tablolarini salt-okunur okur."""
    con = open_readonly_sqlite(ledger_path)
    try:
        objects = {
            str(r[0])
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            ).fetchall()
        }
        if "v_closed_trades" not in objects:
            raise ValueError("Ledger veritabaninda 'v_closed_trades' gorunumu bulunamadi.")

        dec_source = _detect_decision_source(con)
        decision_features_by_id: dict[int, dict[str, Any]] = {}
        decision_stats: dict[str, dict[str, int]] = defaultdict(
            lambda: {"total": 0, "entered": 0, "skipped": 0}
        )

        if dec_source is not None:
            dec_cols = _table_columns(con, dec_source)
            has_bot = "bot" in dec_cols
            has_features = "features" in dec_cols
            has_action = "final_action" in dec_cols
            select_cols = ["id", "setup"]
            if has_features:
                select_cols.append("features")
            if has_action:
                select_cols.append("final_action")

            sql_d = f"SELECT {', '.join(select_cols)} FROM {dec_source}"
            params_d: list[Any] = []
            if bot is not None and has_bot:
                sql_d += " WHERE bot = ?"
                params_d.append(bot)

            for r in con.execute(sql_d, params_d).fetchall():
                did = int(r["id"])
                setup = str(r["setup"] or "").strip().upper()
                if has_features:
                    decision_features_by_id[did] = _parse_json_dict(r["features"])
                if setup:
                    st = decision_stats[setup]
                    st["total"] += 1
                    if has_action:
                        act = str(r["final_action"] or "").strip().lower()
                        if act == "entered":
                            st["entered"] += 1
                        elif act == "skipped":
                            st["skipped"] += 1

        ct_cols = _table_columns(con, "v_closed_trades")
        sql_t = "SELECT * FROM v_closed_trades"
        params_t: list[Any] = []
        if bot is not None and "bot" in ct_cols:
            sql_t += " WHERE bot = ?"
            params_t.append(bot)
        order_parts = []
        if "exit_ts" in ct_cols:
            order_parts.append("exit_ts ASC")
        if "trade_id" in ct_cols:
            order_parts.append("trade_id ASC")
        if order_parts:
            sql_t += " ORDER BY " + ", ".join(order_parts)

        closed_trades: list[dict[str, Any]] = []
        for r in con.execute(sql_t, params_t).fetchall():
            row = dict(r)
            did = row.get("decision_id")
            feats = decision_features_by_id.get(int(did), {}) if did is not None else {}
            if not feats and "features" in row:
                feats = _parse_json_dict(row.get("features"))

            r_mult = _to_float(row.get("r_multiple"))
            if r_mult is None:
                continue

            setup = str(row.get("setup") or "").strip().upper()
            pair = str(row.get("pair") or "").strip().upper()
            side = str(row.get("side") or "").strip().lower()
            exit_ts = str(row.get("exit_ts") or "")
            entry_ts = str(row.get("entry_ts") or "")
            market = infer_market(pair, feats)
            f23 = _extract_f23(feats)

            closed_trades.append(
                {
                    "trade_id": row.get("trade_id"),
                    "decision_id": did,
                    "bot": row.get("bot"),
                    "setup": setup,
                    "pair": pair,
                    "side": side,
                    "market": market,
                    "entry_ts": entry_ts,
                    "exit_ts": exit_ts,
                    "exit_day": exit_ts[:10] if len(exit_ts) >= 10 else "",
                    "r_multiple": r_mult,
                    "entry_price": _to_float(row.get("entry_price")),
                    "exit_price": _to_float(row.get("exit_price")),
                    "planned_entry": _to_float(row.get("planned_entry")),
                    "planned_stop": _to_float(row.get("planned_stop")),
                    "qty": _to_float(row.get("qty")),
                    "planned_risk": _to_float(row.get("planned_risk")),
                    "fee_entry": _to_float(row.get("fee_entry")) or 0.0,
                    "fee_exit": _to_float(row.get("fee_exit")) or 0.0,
                    "funding_paid": _to_float(row.get("funding_paid")) or 0.0,
                    "realized_pnl": _to_float(row.get("realized_pnl")),
                    "f23": f23,
                    "features": feats,
                }
            )

        return closed_trades, dict(decision_stats)
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Istatistiksel yardimcilar (saf Python stdlib)
# ---------------------------------------------------------------------------


def trimmed_net_r(r_vals: Sequence[float], trim_frac: float) -> float | None:
    """En yuksek `trim_frac` oranindaki (en az 1) sansli islemleri ayiklayip kalan Net R'yi doner."""
    n = len(r_vals)
    if n < 2:
        return None
    drop_k = max(1, int(math.ceil(trim_frac * n)))
    if drop_k >= n:
        return None
    ordered = sorted(r_vals)
    return math.fsum(ordered[:-drop_k])


def max_drawdown_r(r_vals: Sequence[float]) -> float:
    """Kronolojik R dizisi uzerinden maksimum dususu (pozitif buyukluk) hesaplar."""
    eq = 0.0
    peak = 0.0
    mdd = 0.0
    for r in r_vals:
        eq += r
        if eq > peak:
            peak = eq
        dd = peak - eq
        if dd > mdd:
            mdd = dd
    return mdd


def _percentile(sorted_vals: Sequence[float], q: float) -> float:
    n = len(sorted_vals)
    if n == 1:
        return float(sorted_vals[0])
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_vals[lo])
    frac = pos - lo
    return float(sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo]))


def bootstrap_mean_ci95(
    r_vals: Sequence[float],
    *,
    iters: int = 1000,
    seed: int = 42,
    salt: str = "",
) -> tuple[float | None, float | None]:
    """Ortalama R icin deterministik bootstrap %95 guven araligi (ci95_low, ci95_high)."""
    n = len(r_vals)
    if n < 2 or iters <= 0:
        return None, None
    rng = random.Random(f"{seed}:{salt}" if salt else seed)
    vals = [float(x) for x in r_vals]
    means: list[float] = []
    for _ in range(iters):
        sample = rng.choices(vals, k=n)
        means.append(math.fsum(sample) / n)
    means.sort()
    return _percentile(means, 0.025), _percentile(means, 0.975)


def _betacf(a: float, b: float, x: float) -> float:
    """Regularize edilmis eksik beta fonksiyonu icin Lentz surekli kesir yaklasimi."""
    max_iter = 200
    eps = 3.0e-12
    fpmin = 1.0e-300

    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d

    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c

        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log(1.0 - x)
    )
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def one_sample_ttest_two_sided(r_vals: Sequence[float]) -> tuple[float | None, float | None]:
    """H0: mu = 0 icin tek-orneklem t-testi (t_stat, iki yonlu p_value)."""
    n = len(r_vals)
    if n < 2:
        return None, None
    mean = math.fsum(r_vals) / n
    ss = math.fsum((x - mean) ** 2 for x in r_vals)
    var = ss / (n - 1)
    if var <= 0.0:
        if abs(mean) <= 1e-12:
            return 0.0, 1.0
        return None, 0.0
    se = math.sqrt(var / n)
    t_stat = mean / se
    df = float(n - 1)
    x = df / (df + t_stat * t_stat)
    p_val = _regularized_incomplete_beta(0.5 * df, 0.5, x)
    p_val = max(0.0, min(1.0, p_val))
    return t_stat, p_val


def benjamini_hochberg_q(p_values: Mapping[str, float | None]) -> dict[str, float | None]:
    """Coklu test duzeltmesi: Benjamini-Hochberg FDR q-degeri."""
    valid = [(sid, float(p)) for sid, p in p_values.items() if p is not None and math.isfinite(p)]
    q_map: dict[str, float | None] = {sid: None for sid in p_values}
    m = len(valid)
    if m == 0:
        return q_map

    valid.sort(key=lambda item: (item[1], item[0]))
    raw_q = [min(1.0, p * m / (idx + 1)) for idx, (_, p) in enumerate(valid)]
    for i in range(m - 2, -1, -1):
        if raw_q[i] > raw_q[i + 1]:
            raw_q[i] = raw_q[i + 1]

    for (sid, _), q in zip(valid, raw_q):
        q_map[sid] = min(1.0, max(0.0, q))
    return q_map


def compute_bist_usd_r(trade: Mapping[str, Any]) -> tuple[float | None, str | None]:
    """BIST islemi icin giris/cikis USDTRY kuru varsa gercek kur-duzeltmeli USD-R hesaplar."""
    if trade.get("market") != "bist":
        return None, None

    feats = trade.get("features") if isinstance(trade.get("features"), Mapping) else {}
    fx_in = None
    for k in ("entry_usdtry", "usdtry_entry", "usdtry_in"):
        fx_in = _to_float(feats.get(k))
        if fx_in is not None and fx_in > 0.0:
            break
    fx_out = None
    for k in ("exit_usdtry", "usdtry_exit", "usdtry_out"):
        fx_out = _to_float(feats.get(k))
        if fx_out is not None and fx_out > 0.0:
            break
    if fx_in is None and fx_out is not None:
        cand = _to_float(feats.get("usdtry_rate"))
        if cand is not None and cand > 0.0:
            fx_in = cand

    if fx_in is not None and fx_out is not None and fx_in > 0.0 and fx_out > 0.0:
        entry_p = _to_float(trade.get("entry_price"))
        exit_p = _to_float(trade.get("exit_price"))
        qty = _to_float(trade.get("qty"))
        planned_risk = _to_float(trade.get("planned_risk"))
        side = str(trade.get("side") or "long").lower()

        if entry_p is not None and exit_p is not None and qty is not None and qty > 0.0:
            if planned_risk is None or planned_risk <= 0.0:
                p_stop = _to_float(trade.get("planned_stop"))
                p_entry = _to_float(trade.get("planned_entry")) or entry_p
                if p_stop is not None:
                    planned_risk = qty * abs(p_entry - p_stop)

            if planned_risk is not None and planned_risk > 0.0:
                entry_usd = entry_p / fx_in
                exit_usd = exit_p / fx_out
                if side == "short":
                    gross_usd = qty * (entry_usd - exit_usd)
                else:
                    gross_usd = qty * (exit_usd - entry_usd)
                fee_in_usd = (float(trade.get("fee_entry") or 0.0)) / fx_in
                fee_out_usd = (
                    float(trade.get("fee_exit") or 0.0) + float(trade.get("funding_paid") or 0.0)
                ) / fx_out
                net_usd = gross_usd - fee_in_usd - fee_out_usd
                risk_usd = planned_risk / fx_in
                if risk_usd > 0.0:
                    return net_usd / risk_usd, "fx_entry_exit"

    precomputed = _to_float(feats.get("net_r_usd"))
    if precomputed is not None:
        return precomputed, "precomputed_net_r_usd"

    return None, None


def _pearson_corr(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    n = len(xs)
    if n < 2 or n != len(ys):
        return None
    mx = math.fsum(xs) / n
    my = math.fsum(ys) / n
    num = math.fsum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.fsum((x - mx) ** 2 for x in xs)
    dy = math.fsum((y - my) ** 2 for y in ys)
    denom = math.sqrt(dx * dy)
    if denom <= 0.0:
        return None
    r = num / denom
    return max(-1.0, min(1.0, r))


def compute_daily_r_correlations(
    trades_by_strategy: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    strategy_ids: Sequence[str],
    threshold: float = HIGH_CORR_THRESHOLD,
    min_common_days: int = MIN_CORR_COMMON_DAYS,
) -> tuple[dict[str, dict[str, float | None]], list[dict[str, Any]]]:
    """Stratejiler arasi gunluk R Pearson korelasyon matrisi ve yuksek korelasyon uyarilari."""
    daily_r: dict[str, dict[str, float]] = {}
    for sid in strategy_ids:
        by_day: dict[str, float] = defaultdict(float)
        for tr in trades_by_strategy.get(sid, ()):
            day = str(tr.get("exit_day") or "")
            if day:
                by_day[day] += float(tr["r_multiple"])
        daily_r[sid] = dict(by_day)

    matrix: dict[str, dict[str, float | None]] = {
        sid: {other: (1.0 if sid == other and len(daily_r[sid]) >= 2 else None) for other in strategy_ids}
        for sid in strategy_ids
    }
    high_pairs: list[dict[str, Any]] = []

    for i, s_a in enumerate(strategy_ids):
        days_a = daily_r[s_a]
        if len(days_a) < min_common_days:
            continue
        for j in range(i + 1, len(strategy_ids)):
            s_b = strategy_ids[j]
            days_b = daily_r[s_b]
            if len(days_b) < min_common_days:
                continue
            common = sorted(set(days_a) & set(days_b))
            if len(common) < min_common_days:
                continue
            xs = [days_a[d] for d in common]
            ys = [days_b[d] for d in common]
            corr = _pearson_corr(xs, ys)
            rounded = _round_opt(corr, 4)
            matrix[s_a][s_b] = rounded
            matrix[s_b][s_a] = rounded
            if corr is not None and corr >= threshold:
                high_pairs.append(
                    {
                        "strategy_a": s_a,
                        "strategy_b": s_b,
                        "correlation": rounded,
                        "common_days": len(common),
                    }
                )

    high_pairs.sort(key=lambda item: (-float(item["correlation"]), item["strategy_a"], item["strategy_b"]))
    return matrix, high_pairs


def _classify_strategy(
    *,
    sample_ready: bool,
    total_r: float,
    avg_r: float | None,
    trim_1pct_r: float | None,
    trim_5pct_r: float | None,
    ci95_low: float | None,
    ci95_high: float | None,
    q_value: float | None,
) -> tuple[str, str]:
    """Eleme onerisi: Aday / Izlemede / Yetersiz Orneklem / Zayif."""
    if not sample_ready or avg_r is None:
        return VERDICT_INSUFFICIENT, "Kapali islem sayisi minimum esigin altinda"

    if (
        total_r <= 0.0
        or avg_r <= 0.0
        or (trim_1pct_r is not None and trim_1pct_r <= 0.0)
        or (ci95_high is not None and ci95_high <= 0.0)
    ):
        if total_r > 0.0 and trim_1pct_r is not None and trim_1pct_r <= 0.0:
            return VERDICT_WEAK, "Pozitif toplam R yalniz tekil sansli islemlere dayaniyor (%1 trim <= 0)"
        return VERDICT_WEAK, "Negatif veya sifir beklenti (Total R / Ort. R <= 0)"

    if (
        (trim_1pct_r is None or trim_1pct_r > 0.0)
        and (trim_5pct_r is None or trim_5pct_r > 0.0)
        and ci95_low is not None
        and ci95_low > 0.0
        and q_value is not None
        and q_value <= 0.10
    ):
        return VERDICT_CANDIDATE, "Pozitif beklenti, %1/%5 trim saglam, %95 GA > 0 ve FDR q <= 0.10"

    return VERDICT_WATCH, "Pozitif R fakat istatistiksel anlamlilik (GA/FDR) veya %5 trim esigi henuz saglanmadi"


def _load_market_status(path: Path | None) -> dict[str, Any] | None:
    if path is None or not path.is_file():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(doc, Mapping):
            return None
        markets_out: dict[str, Any] = {}
        raw_mkts = doc.get("markets")
        if isinstance(raw_mkts, Mapping):
            for mkt, info in raw_mkts.items():
                if isinstance(info, Mapping):
                    markets_out[str(mkt)] = {
                        "status": info.get("status"),
                        "last_attempt_utc": info.get("last_attempt_utc"),
                        "note": info.get("note"),
                    }
        return {
            "path": str(path),
            "updated_at_utc": doc.get("updated_at_utc"),
            "last_successful_data_utc": doc.get("last_successful_data_utc"),
            "usdtry_rate": _to_float(doc.get("usdtry_rate")),
            "markets": markets_out,
        }
    except (OSError, ValueError):
        return None


def build_selection_report(
    *,
    ledger_path: Path,
    strategies_path: Path | None = DEFAULT_STRATEGIES,
    market_status_path: Path | None = None,
    min_trades: int = 30,
    bootstrap_iters: int = 1000,
    seed: int = 42,
    bot: str | None = None,
) -> dict[str, Any]:
    """Tum 32 strateji icin Faz 5 secim/eleme raporunu (sozluk olarak) uretir."""
    catalog = load_strategy_catalog(strategies_path)
    closed_trades, decision_stats = load_closed_trades_and_decisions(ledger_path, bot=bot)
    market_status = _load_market_status(market_status_path)

    trades_by_strategy: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for tr in closed_trades:
        if tr["setup"]:
            trades_by_strategy[tr["setup"]].append(tr)

    strategy_ids: list[str] = list(catalog["strategies"])
    known = set(strategy_ids)
    for extra in sorted(trades_by_strategy):
        if extra not in known:
            strategy_ids.append(extra)
            known.add(extra)

    # Ilk gecis: strateji bazli metrikler + ham p-degerleri
    raw_items: dict[str, dict[str, Any]] = {}
    p_values: dict[str, float | None] = {}

    for sid in strategy_ids:
        trades = trades_by_strategy.get(sid, [])
        r_vals = [float(t["r_multiple"]) for t in trades]
        n = len(r_vals)
        sample_ready = n >= min_trades

        wins = sum(1 for r in r_vals if r > 1e-12)
        losses = sum(1 for r in r_vals if r < -1e-12)
        breakevens = n - wins - losses

        total_r = math.fsum(r_vals) if n else 0.0
        avg_r = (total_r / n) if n else None
        win_rate = (wins / n) if n else None

        gross_win_r = math.fsum(r for r in r_vals if r > 1e-12)
        gross_loss_r = math.fsum(abs(r) for r in r_vals if r < -1e-12)
        profit_factor = (gross_win_r / gross_loss_r) if gross_loss_r > 0.0 else None

        t1_r = trimmed_net_r(r_vals, 0.01)
        t5_r = trimmed_net_r(r_vals, 0.05)

        mdd = max_drawdown_r(r_vals) if n else 0.0
        mar = (total_r / abs(mdd)) if (n and abs(mdd) > 0.0) else None

        ci_lo, ci_hi = bootstrap_mean_ci95(
            r_vals, iters=bootstrap_iters, seed=seed, salt=sid
        )
        t_stat, p_val = one_sample_ttest_two_sided(r_vals)
        p_values[sid] = p_val

        # Piyasa kirilimi
        market_breakdown: dict[str, dict[str, Any]] = {}
        for mkt in MARKETS:
            m_rs = [float(t["r_multiple"]) for t in trades if t["market"] == mkt]
            m_n = len(m_rs)
            m_tot = math.fsum(m_rs) if m_n else 0.0
            market_breakdown[mkt] = {
                "n": m_n,
                "total_r": round(m_tot, 4),
                "avg_r": round(m_tot / m_n, 4) if m_n else None,
            }

        # F23 rejim kirilimi (f23 > 0 uyumlu vs f23 <= 0 karsit)
        f23_aligned = [float(t["r_multiple"]) for t in trades if t["f23"] is not None and t["f23"] > 0.0]
        f23_counter = [float(t["r_multiple"]) for t in trades if t["f23"] is not None and t["f23"] <= 0.0]
        f23_missing = sum(1 for t in trades if t["f23"] is None)
        f23_breakdown = {
            "aligned": {
                "n": len(f23_aligned),
                "total_r": round(math.fsum(f23_aligned), 4) if f23_aligned else 0.0,
                "avg_r": round(math.fsum(f23_aligned) / len(f23_aligned), 4) if f23_aligned else None,
            },
            "counter": {
                "n": len(f23_counter),
                "total_r": round(math.fsum(f23_counter), 4) if f23_counter else 0.0,
                "avg_r": round(math.fsum(f23_counter) / len(f23_counter), 4) if f23_counter else None,
            },
            "missing_n": f23_missing,
        }

        # BIST kur-duzeltmeli USD-R ozeti
        bist_trades = [t for t in trades if t["market"] == "bist"]
        bist_usd_vals: list[float] = []
        bist_try_vals: list[float] = []
        bist_fx_exact_n = 0
        for bt in bist_trades:
            usd_r, src = compute_bist_usd_r(bt)
            if usd_r is not None:
                bist_usd_vals.append(usd_r)
                bist_try_vals.append(float(bt["r_multiple"]))
                if src == "fx_entry_exit":
                    bist_fx_exact_n += 1
        bist_usd_summary = {
            "bist_n": len(bist_trades),
            "usd_r_n": len(bist_usd_vals),
            "fx_entry_exit_n": bist_fx_exact_n,
            "total_usd_r": round(math.fsum(bist_usd_vals), 4) if bist_usd_vals else None,
            "avg_usd_r": round(math.fsum(bist_usd_vals) / len(bist_usd_vals), 4) if bist_usd_vals else None,
            "total_try_r_matched": round(math.fsum(bist_try_vals), 4) if bist_try_vals else None,
        }

        dstat = decision_stats.get(sid, {"total": 0, "entered": 0, "skipped": 0})

        raw_items[sid] = {
            "strategy_id": sid,
            "display_name": catalog["display_names"].get(sid, sid),
            "tier": catalog["tiers_by_strategy"].get(sid, "unlisted"),
            "n": n,
            "sample_ready": sample_ready,
            "decisions": dict(dstat),
            "wins": wins,
            "losses": losses,
            "breakevens": breakevens,
            "total_r": round(total_r, 4),
            "avg_r": _round_opt(avg_r, 4),
            "win_rate": _round_opt(win_rate, 4),
            "profit_factor": _round_opt(profit_factor, 4),
            "trim_1pct_r": _round_opt(t1_r, 4),
            "trim_5pct_r": _round_opt(t5_r, 4),
            "max_dd_r": round(mdd, 4),
            "mar": _round_opt(mar, 4),
            "ci95_low": _round_opt(ci_lo, 4),
            "ci95_high": _round_opt(ci_hi, 4),
            "t_stat": _round_opt(t_stat, 4),
            "p_value": _round_opt(p_val, 6),
            "q_value": None,
            "markets": market_breakdown,
            "f23_regime": f23_breakdown,
            "bist_usd_r": bist_usd_summary,
            "_raw": {
                "total_r": total_r,
                "avg_r": avg_r,
                "trim_1pct_r": t1_r,
                "trim_5pct_r": t5_r,
                "ci95_low": ci_lo,
                "ci95_high": ci_hi,
            },
        }

    # Ikinci gecis: BH FDR q-degerleri ve eleme karari
    q_values = benjamini_hochberg_q(p_values)
    strategies_out: list[dict[str, Any]] = []
    verdict_counts: dict[str, int] = {
        VERDICT_CANDIDATE: 0,
        VERDICT_WATCH: 0,
        VERDICT_INSUFFICIENT: 0,
        VERDICT_WEAK: 0,
    }

    for sid in strategy_ids:
        item = raw_items[sid]
        q_raw = q_values.get(sid)
        item["q_value"] = _round_opt(q_raw, 6)
        raw_m = item.pop("_raw")
        verdict, reason = _classify_strategy(
            sample_ready=item["sample_ready"],
            total_r=raw_m["total_r"],
            avg_r=raw_m["avg_r"],
            trim_1pct_r=raw_m["trim_1pct_r"],
            trim_5pct_r=raw_m["trim_5pct_r"],
            ci95_low=raw_m["ci95_low"],
            ci95_high=raw_m["ci95_high"],
            q_value=q_raw,
        )
        item["verdict"] = verdict
        item["verdict_reason"] = reason
        verdict_counts[verdict] += 1
        strategies_out.append(item)

    strategies_out.sort(
        key=lambda x: (
            _VERDICT_ORDER.get(x["verdict"], 99),
            -x["total_r"],
            -x["n"],
            x["strategy_id"],
        )
    )

    corr_matrix, high_corr_pairs = compute_daily_r_correlations(
        trades_by_strategy,
        strategy_ids=strategy_ids,
        threshold=HIGH_CORR_THRESHOLD,
        min_common_days=MIN_CORR_COMMON_DAYS,
    )

    total_closed = len(closed_trades)
    sample_ready_count = sum(1 for s in strategies_out if s["sample_ready"])

    return {
        "schema": "faz5_strategy_selection_report/1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "config": {
            "ledger_path": str(ledger_path),
            "strategies_path": str(strategies_path) if strategies_path else None,
            "market_status_path": str(market_status_path) if market_status_path else None,
            "min_trades": min_trades,
            "bootstrap_iters": bootstrap_iters,
            "seed": seed,
            "bot": bot,
            "high_corr_threshold": HIGH_CORR_THRESHOLD,
            "min_corr_common_days": MIN_CORR_COMMON_DAYS,
        },
        "summary": {
            "strategy_count": len(strategies_out),
            "total_closed_trades": total_closed,
            "sample_ready_count": sample_ready_count,
            "verdict_counts": verdict_counts,
            "high_correlation_pair_count": len(high_corr_pairs),
        },
        "market_status": market_status,
        "strategies": strategies_out,
        "correlations": {
            "threshold": HIGH_CORR_THRESHOLD,
            "min_common_days": MIN_CORR_COMMON_DAYS,
            "high_correlation_pairs": high_corr_pairs,
            "matrix": corr_matrix,
        },
    }


def _fmt_num(val: float | None, fmt: str = "+.2f") -> str:
    if val is None:
        return "-"
    return format(val, fmt)


def _fmt_pct(val: float | None) -> str:
    if val is None:
        return "-"
    return f"{val * 100.0:.1f}%"


def render_markdown_report(report: Mapping[str, Any]) -> str:
    """Turkce, sade, yonetici ozetli Markdown rapor uretir."""
    cfg = report["config"]
    summ = report["summary"]
    vc = summ["verdict_counts"]
    strategies: Sequence[Mapping[str, Any]] = report["strategies"]
    corr = report["correlations"]
    high_pairs: Sequence[Mapping[str, Any]] = corr["high_correlation_pairs"]
    mkt_status = report.get("market_status")

    lines: list[str] = []
    lines.append("# Faz 5 — Gerçek Strateji Eleme Raporu (Bot Dışı / Salt-Okunur)")
    lines.append("")
    lines.append(f"- **Üretim Zamanı (UTC):** `{report['generated_at_utc']}`")
    lines.append(f"- **Defter (Salt-Okunur):** `{cfg['ledger_path']}`")
    lines.append(
        f"- **Örneklem Eşiği:** `n >= {cfg['min_trades']}` | "
        f"**Bootstrap:** `{cfg['bootstrap_iters']}` tekrar (`seed={cfg['seed']}`) | "
        f"**Korelasyon Uyarı Eşiği:** `r >= {cfg['high_corr_threshold']:.2f}`"
    )
    lines.append("")

    # Yonetici Ozeti
    lines.append("## Yönetici Özeti")
    lines.append("")
    lines.append(
        f"Toplam **{summ['strategy_count']}** strateji ve **{summ['total_closed_trades']}** kapalı işlem "
        f"incelendi. Örneklem eşiğini (`n >= {cfg['min_trades']}`) karşılayan strateji sayısı: "
        f"**{summ['sample_ready_count']}**."
    )
    lines.append("")
    lines.append("| Eleme Önerisi | Strateji Sayısı |")
    lines.append("| :--- | ---: |")
    for label in (VERDICT_CANDIDATE, VERDICT_WATCH, VERDICT_INSUFFICIENT, VERDICT_WEAK):
        lines.append(f"| **{label}** | {vc.get(label, 0)} |")
    lines.append("")

    if mkt_status:
        lines.append("## Piyasa Durumu Özeti (`multi_market_status.json`)")
        lines.append("")
        usdtry_s = f"{mkt_status['usdtry_rate']:.4f}" if mkt_status.get("usdtry_rate") else "-"
        lines.append(
            f"- **Güncelleme (UTC):** `{mkt_status.get('updated_at_utc') or '-'}` | "
            f"**USDTRY:** `{usdtry_s}`"
        )
        for mkt, info in sorted((mkt_status.get("markets") or {}).items()):
            lines.append(f"- `{mkt}`: durum=`{info.get('status') or '-'}` — {info.get('note') or ''}")
        lines.append("")

    # Ana Strateji Tablosu
    lines.append("## Strateji Eleme Tablosu")
    lines.append("")
    lines.append(
        "| Strateji | Ad | n (K/Z/B) | Yeterli | Toplam R | Ort. R | WR | PF | %1 Trim R | %5 Trim R | "
        "MaxDD R | MAR | %95 GA | p-değeri | FDR q | Eleme Önerisi |"
    )
    lines.append(
        "| :--- | :--- | :---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: | "
        "---: | ---: | :---: | ---: | ---: | :--- |"
    )
    for s in strategies:
        n_detail = f"{s['n']} ({s['wins']}/{s['losses']}/{s['breakevens']})"
        ready_s = "Evet" if s["sample_ready"] else "Hayır"
        ci_s = (
            f"[{s['ci95_low']:+.2f}, {s['ci95_high']:+.2f}]"
            if s["ci95_low"] is not None and s["ci95_high"] is not None
            else "-"
        )
        p_s = f"{s['p_value']:.4f}" if s["p_value"] is not None else "-"
        q_s = f"{s['q_value']:.4f}" if s["q_value"] is not None else "-"
        pf_s = f"{s['profit_factor']:.2f}" if s["profit_factor"] is not None else "-"
        lines.append(
            f"| `{s['strategy_id']}` | {s['display_name']} | {n_detail} | {ready_s} | "
            f"{_fmt_num(s['total_r'], '+.2f')} | {_fmt_num(s['avg_r'], '+.3f')} | {_fmt_pct(s['win_rate'])} | "
            f"{pf_s} | {_fmt_num(s['trim_1pct_r'], '+.2f')} | {_fmt_num(s['trim_5pct_r'], '+.2f')} | "
            f"{s['max_dd_r']:.2f} | {_fmt_num(s['mar'], '+.2f')} | {ci_s} | {p_s} | {q_s} | **{s['verdict']}** |"
        )
    lines.append("")
    lines.append("_Not: `n (K/Z/B)` = Toplam (Kazanç `r>0` / Zarar `r<0` / Başabaş `r==0`). Sıfır kayıpta `PF = -` (`None`)._")
    lines.append("")

    # Piyasa Kirilimi
    lines.append("## Piyasa Kırılımı (crypto / us / bist / commodity)")
    lines.append("")
    lines.append("| Strateji | Crypto (n / Top.R / Ort.R) | US (n / Top.R / Ort.R) | BIST (n / Top.R / Ort.R) | Commodity (n / Top.R / Ort.R) |")
    lines.append("| :--- | :---: | :---: | :---: | :---: |")
    for s in strategies:
        if s["n"] == 0:
            continue
        cells = []
        for mkt in MARKETS:
            m = s["markets"][mkt]
            if m["n"] == 0:
                cells.append("0 / - / -")
            else:
                cells.append(f"{m['n']} / {m['total_r']:+.2f} / {_fmt_num(m['avg_r'], '+.3f')}")
        lines.append(f"| `{s['strategy_id']}` | {' | '.join(cells)} |")
    lines.append("")

    # F23 Rejim ve BIST USD-R Ozeti
    lines.append("## F23 Rejim Kırılımı ve BIST Kur-Düzeltmeli USD-R Özeti")
    lines.append("")
    lines.append(
        "| Strateji | F23 Uyumlu (`>0`) n / Ort.R | F23 Karşıt (`<=0`) n / Ort.R | "
        "BIST n (USD-R n) | BIST USD-R Top. | BIST USD-R Ort. |"
    )
    lines.append("| :--- | :---: | :---: | :---: | ---: | ---: |")
    any_f23_or_bist = False
    for s in strategies:
        al = s["f23_regime"]["aligned"]
        ct = s["f23_regime"]["counter"]
        bu = s["bist_usd_r"]
        if al["n"] == 0 and ct["n"] == 0 and bu["bist_n"] == 0:
            continue
        any_f23_or_bist = True
        al_s = f"{al['n']} / {_fmt_num(al['avg_r'], '+.3f')}" if al["n"] else "-"
        ct_s = f"{ct['n']} / {_fmt_num(ct['avg_r'], '+.3f')}" if ct["n"] else "-"
        bist_n_s = f"{bu['bist_n']} ({bu['usd_r_n']})" if bu["bist_n"] else "-"
        lines.append(
            f"| `{s['strategy_id']}` | {al_s} | {ct_s} | {bist_n_s} | "
            f"{_fmt_num(bu['total_usd_r'], '+.2f')} | {_fmt_num(bu['avg_usd_r'], '+.3f')} |"
        )
    if not any_f23_or_bist:
        lines.append("| _Veri yok_ | - | - | - | - | - |")
    lines.append("")

    # Yuksek Korelasyonlu Ciftler
    lines.append(f"## Yüksek Korelasyonlu Strateji Çiftleri (`r >= {corr['threshold']:.2f}`)")
    lines.append("")
    if high_pairs:
        lines.append("| Strateji A | Strateji B | Günlük R Korelasyonu (r) | Ortak Gün |")
        lines.append("| :--- | :--- | ---: | ---: |")
        for pair in high_pairs:
            lines.append(
                f"| `{pair['strategy_a']}` | `{pair['strategy_b']}` | "
                f"**{pair['correlation']:+.4f}** | {pair['common_days']} |"
            )
    else:
        lines.append(
            f"Ortak aktif gün sayısı `>= {corr['min_common_days']}` olup "
            f"`r >= {corr['threshold']:.2f}` eşiğine ulaşan strateji çifti bulunmadı."
        )
    lines.append("")

    return "\n".join(lines)


def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Faz 5 — Bot Disi Gercek Strateji Eleme Raporu (Salt-Okunur Offline CLI)"
    )
    p.add_argument(
        "--ledger",
        type=Path,
        default=DEFAULT_LEDGER,
        help=f"Salt-okunur acilacak ledger.sqlite yolu (varsayilan: {DEFAULT_LEDGER})",
    )
    p.add_argument(
        "--strategies",
        type=Path,
        default=DEFAULT_STRATEGIES,
        help=f"Strateji katalog JSON yolu (varsayilan: {DEFAULT_STRATEGIES})",
    )
    p.add_argument(
        "--market-status",
        type=Path,
        default=None,
        help="Opsiyonel multi_market_status.json yolu",
    )
    p.add_argument(
        "--out-md",
        type=Path,
        default=None,
        help="Markdown rapor cikti dosya yolu",
    )
    p.add_argument(
        "--out-json",
        type=Path,
        default=None,
        help="JSON rapor cikti dosya yolu",
    )
    p.add_argument(
        "--min-trades",
        type=int,
        default=30,
        help="Orneklem yeterlilik esigi (varsayilan: 30)",
    )
    p.add_argument(
        "--bootstrap-iters",
        type=int,
        default=1000,
        help="Bootstrap iterasyon sayisi (varsayilan: 1000)",
    )
    p.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Deterministik bootstrap tohumu (varsayilan: 42)",
    )
    p.add_argument(
        "--bot",
        type=str,
        default=None,
        help="Opsiyonel bot filtresi (orn. learner veya twin)",
    )
    return p


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)

    if args.min_trades < 1:
        print("Hata: --min-trades >= 1 olmali.", file=sys.stderr)
        return 2
    if args.bootstrap_iters < 0:
        print("Hata: --bootstrap-iters >= 0 olmali.", file=sys.stderr)
        return 2

    try:
        report = build_selection_report(
            ledger_path=args.ledger,
            strategies_path=args.strategies,
            market_status_path=args.market_status,
            min_trades=args.min_trades,
            bootstrap_iters=args.bootstrap_iters,
            seed=args.seed,
            bot=args.bot,
        )
    except (FileNotFoundError, ValueError, sqlite3.Error) as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 1

    md_text = render_markdown_report(report)

    if args.out_md is not None:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(md_text, encoding="utf-8")

    if args.out_json is not None:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    if args.out_md is None and args.out_json is None:
        print(md_text)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
