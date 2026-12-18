#!/usr/bin/env python3
"""SG-ML-Otonom — 15 Dakikalık Canlı Stop & Açık Pozisyon Fiyat İzleyici (v7).

Amaç:
- Yalnızca ledger.sqlite içindeki AÇIK Ana Strateji pozisyonlarının canlı fiyatını çeker.
- Kriptoda Binance Spot 5m klines (limit=3, son 15 dk penceresi) ile high/low/close aralığını okur
  (fitil körlüğünü ve spot/futures farkını önler; fallback yine Binance Spot ticker'dır).
- Ağ isteklerini .paper-state.lock dışında yapar; kilidi yalnızca DB/JSON yazım aşamasında alır.
- Fiyat koruyucu stop seviyesine değdiği anda gece kapanışını beklemeden işlemi kapatır ve
  notifications_main.jsonl'e anında main_close_notification/1 yazar (Telegram anında bildirir).
- Stop tetiklenmeyen açık pozisyonların status.json içindeki mark / P&L / R değerlerini günceller
  (contract_multiplier uygular, partial_taken varsa kalan miktarı korur).
- Yeni işlem AÇMAZ, strateji kurallarına müdahale etmez, faz_d_bars.sqlite'a dokunmaz,
  live_execution_disabled=True kilidini zorunlu tutar.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import math
import os
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote
from urllib.request import Request, urlopen

_HERE = Path(__file__).resolve().parent
_REPO_TRADER = _HERE.parent
_SRC_DIR = _REPO_TRADER / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import crypto29_auto_scanner as SCANNER  # noqa: E402
import live_paper_tracker as TRACKER  # noqa: E402
import multi_market_paper_updater as MMU  # noqa: E402
import sync_panel_readonly as SYNC  # noqa: E402
from trader_core import ledger as L  # noqa: E402
from trader_engine.errors import LiveExecutionDisabledError  # noqa: E402
from trader_engine.execution_guard import (  # noqa: E402
    assert_no_live_env_override,
    assert_supported_mode,
    block_live_entrypoint,
)
from trader_engine.instruments import (  # noqa: E402
    AssetClass,
    InstrumentMetadata,
    load_universe_config,
    to_legacy_symbol_rules,
)
from trader_engine.swing import SwingCostProfile, load_paper_strategy_contract  # noqa: E402
from trader_engine.swing.indicators import EPS  # noqa: E402

UTC = timezone.utc
DEFAULT_LEARNER_DIR = _REPO_TRADER / "var" / "learner"
BINANCE_SPOT_KLINES = "https://api.binance.com/api/v3/klines"
BINANCE_SPOT_TICKER = "https://api.binance.com/api/v3/ticker/price?symbol={symbol}"
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"

_TF_SECONDS: dict[str, int] = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "4h": 4 * 3600,
    "1d": 86400,
}


@contextlib.contextmanager
def _paper_state_lock(path: Path) -> Iterator[None]:
    """DB/JSON yazım aşamasını korumak için süreçler arası dosya kilidi."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def _finite(v: Any) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    try:
        f = float(v)
        return f if (math.isfinite(f) and f > 0.0) else None
    except (ValueError, TypeError):
        return None


def _estimate_bars_held(entry_ts: Any, now_utc: datetime, tf: str) -> int:
    """Açık pozisyonun giriş zamanından itibaren yaklaşık tutulduğu bar sayısını (>= 0) hesaplar."""
    dt_entry: datetime | None = None
    if isinstance(entry_ts, datetime):
        dt_entry = entry_ts.astimezone(UTC) if entry_ts.tzinfo else entry_ts.replace(tzinfo=UTC)
    elif isinstance(entry_ts, str) and entry_ts.strip():
        try:
            parsed = datetime.fromisoformat(entry_ts.strip().replace("Z", "+00:00"))
            dt_entry = parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)
        except ValueError:
            dt_entry = None
    if dt_entry is None:
        return 0
    bar_sec = _TF_SECONDS.get(str(tf).strip().lower(), 86400)
    elapsed_s = (now_utc.astimezone(UTC) - dt_entry).total_seconds()
    return max(0, int(elapsed_s // bar_sec))


def _resolve_effective_qty(trade_qty: float, status_pos: Mapping[str, Any] | None) -> tuple[float, bool]:
    """partial_taken bilgisi varsa kalan miktarı korur; yoksa işlem giriş miktarını döner."""
    if not isinstance(status_pos, Mapping):
        return float(trade_qty), False
    partial_taken = bool(status_pos.get("partial_taken"))
    rem_qty = _finite(status_pos.get("remaining_qty"))
    if rem_qty is not None:
        return rem_qty, partial_taken
    rem_frac = _finite(status_pos.get("remaining_qty_frac"))
    if rem_frac is not None and rem_frac <= 1.0:
        return float(trade_qty) * rem_frac, partial_taken
    if partial_taken:
        pos_qty = _finite(status_pos.get("qty"))
        if pos_qty is not None and pos_qty < float(trade_qty):
            return pos_qty, True
        return float(trade_qty) * 0.5, True
    return float(trade_qty), False


def _default_http_get(url: str, params: Mapping[str, Any] | None = None, timeout: float = 12.0) -> tuple[int, Any]:
    if params:
        q = "&".join(f"{quote(str(k))}={quote(str(v))}" for k, v in params.items())
        full_url = f"{url}{'&' if '?' in url else '?'}{q}"
    else:
        full_url = url
    req = Request(full_url, headers={"User-Agent": "Mozilla/5.0 (compatible; SG-ML-Otonom/1.0)"})
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310
        raw = resp.read().decode("utf-8", errors="replace")
        return int(resp.status), json.loads(raw)


def fetch_live_quote(
    meta: InstrumentMetadata,
    *,
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
) -> dict[str, float] | None:
    """Tek bir açık enstrüman için anlık {price, high, low} döner (yoksa None)."""
    if meta.asset_class == AssetClass.CRYPTO:
        sym = str(meta.provider_symbol or meta.symbol).upper()
        candidates = [sym]
        if sym == "GRAMUSDT":
            candidates.append("TONUSDT")

        # 1. Öncelik: Binance Spot 5m klines (son 3 bar = 15dk high/low/close penceresi)
        for cand in candidates:
            try:
                st, body = http_get(
                    BINANCE_SPOT_KLINES,
                    params={"symbol": cand, "interval": "5m", "limit": 3},
                )
                if st == 200 and isinstance(body, list) and body:
                    highs: list[float] = []
                    lows: list[float] = []
                    closes: list[float] = []
                    for row in body:
                        if not isinstance(row, (list, tuple)) or len(row) < 5:
                            continue
                        hi = _finite(row[2])
                        lo = _finite(row[3])
                        cl = _finite(row[4])
                        if hi is not None:
                            highs.append(hi)
                        if lo is not None:
                            lows.append(lo)
                        if cl is not None:
                            closes.append(cl)
                    if closes:
                        px = closes[-1]
                        hi_v = max(highs, default=px)
                        lo_v = min(lows, default=px)
                        return {
                            "price": px,
                            "high": max(px, hi_v),
                            "low": min(px, lo_v),
                        }
            except Exception:  # noqa: BLE001
                continue

        # 2. Fallback: Binance Spot anlık ticker
        for cand in candidates:
            try:
                st, body = http_get(BINANCE_SPOT_TICKER.format(symbol=quote(cand, safe="")))
                if st == 200 and isinstance(body, Mapping):
                    px = _finite(body.get("price"))
                    if px is not None:
                        return {"price": px, "high": px, "low": px}
            except Exception:  # noqa: BLE001
                continue
        return None

    # US / BIST / Commodity -> Yahoo Finance 5m intraday son bar + regularMarketPrice
    ysym, mult = MMU.resolve_yahoo_symbol(meta)
    try:
        st, body = http_get(
            YAHOO_CHART_URL.format(symbol=quote(ysym, safe="")),
            params={"interval": "5m", "range": "1d"},
        )
        if st != 200 or not isinstance(body, Mapping):
            return None
        res = ((body.get("chart") or {}).get("result") or [])
        if not res or not isinstance(res[0], Mapping):
            return None
        r0 = res[0]
        meta_y = r0.get("meta") if isinstance(r0.get("meta"), Mapping) else {}
        rmp = _finite(meta_y.get("regularMarketPrice"))
        quote_block = (((r0.get("indicators") or {}).get("quote") or [{}])[0])
        closes = [v for v in (_finite(x) for x in (quote_block.get("close") or [])) if v is not None]
        highs = [v for v in (_finite(x) for x in (quote_block.get("high") or [])) if v is not None]
        lows = [v for v in (_finite(x) for x in (quote_block.get("low") or [])) if v is not None]

        px = rmp or (closes[-1] if closes else None)
        if px is None:
            return None
        # Son 3 adet 5dk bar (son 15dk penceresi) en yüksek / en düşük
        hi = max(highs[-3:], default=px)
        lo = min(lows[-3:], default=px)
        return {
            "price": px * mult,
            "high": max(px, hi) * mult,
            "low": min(px, lo) * mult,
        }
    except Exception:  # noqa: BLE001
        return None


def _fetch_usdtry(http_get: Callable[..., tuple[int, Any]]) -> float | None:
    try:
        st, body = http_get(
            YAHOO_CHART_URL.format(symbol=quote("USDTRY=X", safe="")),
            params={"interval": "1d", "range": "5d"},
        )
        if st == 200 and isinstance(body, Mapping):
            res = ((body.get("chart") or {}).get("result") or [])
            if res and isinstance(res[0], Mapping):
                closes = (((res[0].get("indicators") or {}).get("quote") or [{}])[0]).get("close") or []
                valid = [v for v in (_finite(x) for x in closes) if v is not None]
                if valid:
                    return round(valid[-1], 4)
    except Exception:  # noqa: BLE001
        return None
    return None


def _load_status_doc(status_path: Path) -> tuple[dict[str, Any], dict[int, float], dict[int, Mapping[str, Any]]]:
    status_doc: dict[str, Any] = {}
    status_stop_by_tid: dict[int, float] = {}
    status_pos_by_tid: dict[int, Mapping[str, Any]] = {}
    if status_path.is_file():
        try:
            loaded = json.loads(status_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                status_doc = loaded
                for pos in loaded.get("open_positions") or []:
                    if isinstance(pos, Mapping) and pos.get("trade_id") is not None:
                        tid = int(pos["trade_id"])
                        status_pos_by_tid[tid] = pos
                        st_v = _finite(pos.get("stop"))
                        if st_v is not None:
                            status_stop_by_tid[tid] = st_v
        except (OSError, ValueError):
            status_doc = {}
    return status_doc, status_stop_by_tid, status_pos_by_tid


def run_live_stop_watch(
    *,
    universe_path: Path = SCANNER.DEFAULT_UNIVERSE_PATH,
    paper_strategies_path: Path = SCANNER.DEFAULT_PAPER_STRATEGIES_PATH,
    learner_dir: Path = DEFAULT_LEARNER_DIR,
    sync_dest_dir: Path | None = None,
    state_lock_path: Path | None = None,
    now_override: datetime | None = None,
    mode: str = "paper",
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
) -> dict[str, Any]:
    """Açık Ana pozisyonları anlık fiyatla denetler; stop değerse anında kapatır ve bildirir."""
    assert_no_live_env_override(os.environ, context="live_stop_watcher")
    if str(mode).strip().lower() in ("live", "testnet"):
        block_live_entrypoint(f"live_stop_watcher mode={mode!r}")
    assert_supported_mode(mode, context="live_stop_watcher")

    contract = load_paper_strategy_contract(paper_strategies_path)
    if contract.get("live_execution_disabled") is not True:
        raise LiveExecutionDisabledError("paper_strategies.json live_execution_disabled=True zorunludur")

    now_utc = (now_override or datetime.now(UTC)).astimezone(UTC)
    ledger_path = learner_dir / "ledger.sqlite"
    status_path = learner_dir / "status.json"
    notif_path = learner_dir / "notifications_main.jsonl"
    lock_path = state_lock_path or (learner_dir / ".paper-state.lock")

    if not ledger_path.is_file():
        return {"checked": 0, "closed": 0, "updated_marks": 0, "note": "ledger_yok"}

    universe = load_universe_config(universe_path, allow_fixture=False)
    inst_by_id = {i.instrument_id: i for i in universe.instruments if i.active}
    inst_by_pair = {to_legacy_symbol_rules(i).pair: i for i in universe.instruments if i.active}
    main_strategies = {s.strip().upper() for s in contract["tiers"]["main"]["strategies"]}
    exit_policies_map: Mapping[str, Mapping[str, str]] = contract["exit_policies"]
    cost_profile = SwingCostProfile(fee_bps_per_side=10.0, entry_slip_bps=2.0, exit_slip_bps=2.0, stop_slip_bps=5.0)
    fee_rate = cost_profile.fee_bps_per_side / 10_000.0

    # -----------------------------------------------------------------------
    # FAZ 1 (KİLİTSİZ): Açık enstrümanları oku ve canlı fiyatları ağdan çek
    # -----------------------------------------------------------------------
    metas_to_fetch: dict[str, InstrumentMetadata] = {}
    has_bist = False
    led_ro = L.open_ledger(str(ledger_path), "learner", clock=lambda: now_utc)
    try:
        preview_open = led_ro.list_open_trades()
        if not preview_open:
            return {"checked": 0, "closed": 0, "updated_marks": 0, "note": "acik_pozisyon_yok"}
        preview_decisions = {d.id: d for d in led_ro.list_decisions()}
        for t in preview_open:
            d = preview_decisions.get(t.decision_id)
            feats = d.features if (d is not None and isinstance(d.features, Mapping)) else {}
            iid = str(feats.get("instrument_id") or "")
            meta = inst_by_id.get(iid) or inst_by_pair.get(t.pair)
            if meta is None:
                continue
            metas_to_fetch[meta.instrument_id] = meta
            if TRACKER._market_of_instrument(meta) == "bist":
                has_bist = True
    finally:
        led_ro.close()

    usdtry_rate: float | None = _fetch_usdtry(http_get) if has_bist else None
    quotes_by_iid: dict[str, dict[str, float]] = {}
    for iid, meta in metas_to_fetch.items():
        q = fetch_live_quote(meta, http_get=http_get)
        if q is not None:
            quotes_by_iid[iid] = q

    # -----------------------------------------------------------------------
    # FAZ 2 (KİLİTLİ): Yalnızca DB / JSON yazım aşamasında .paper-state.lock al
    # -----------------------------------------------------------------------
    close_notifs: list[dict[str, Any]] = []
    updated_open_by_tid: dict[int, dict[str, Any]] = {}
    closed_tids: set[int] = set()
    checked = 0

    with _paper_state_lock(lock_path):
        status_doc, status_stop_by_tid, status_pos_by_tid = _load_status_doc(status_path)
        led = L.open_ledger(str(ledger_path), "learner", clock=lambda: now_utc)
        try:
            open_trades = led.list_open_trades()
            if not open_trades:
                return {"checked": 0, "closed": 0, "updated_marks": 0, "note": "acik_pozisyon_yok"}

            decisions = {d.id: d for d in led.list_decisions()}

            for t in open_trades:
                d = decisions.get(t.decision_id)
                feats = d.features if (d is not None and isinstance(d.features, Mapping)) else {}
                iid = str(feats.get("instrument_id") or "")
                meta = inst_by_id.get(iid) or inst_by_pair.get(t.pair)
                if meta is None:
                    continue

                q = quotes_by_iid.get(meta.instrument_id)
                if q is None:
                    continue
                checked += 1

                mkt = TRACKER._market_of_instrument(meta)
                tf = str((d.trigger_tf if d is not None else None) or TRACKER.MARKET_PRIMARY_TF[mkt][0])
                short_sid = TRACKER._short_sid(str(t.setup or (d.setup if d is not None else "C10")))
                exit_pol = str(feats.get("exit_policy") or exit_policies_map.get(short_sid, {}).get(mkt, "EX-D"))

                planned_stop = _finite(d.planned_stop) if d is not None else None
                active_stop = status_stop_by_tid.get(t.trade_id) or planned_stop
                if active_stop is None:
                    continue

                entry_px = float(t.entry_price)
                risk_dist = max(abs(entry_px - (planned_stop or active_stop)), EPS)
                mult = float(meta.contract_multiplier)
                eff_qty, partial_taken = _resolve_effective_qty(float(t.qty), status_pos_by_tid.get(t.trade_id))
                live_px = q["price"]
                live_hi = q["high"]
                live_lo = q["low"]

                stop_hit = (
                    (live_lo <= active_stop or live_px <= active_stop)
                    if t.side == "long"
                    else (live_hi >= active_stop or live_px >= active_stop)
                )

                if stop_hit:
                    # Korumacı çıkış fiyatı: stop veya daha kötüsü (iyimser dolum yasağı)
                    exit_px = min(active_stop, live_px) if t.side == "long" else max(active_stop, live_px)
                    slip_mult = cost_profile.stop_slip_bps / 10_000.0
                    exit_px = exit_px * (1.0 - slip_mult) if t.side == "long" else exit_px * (1.0 + slip_mult)
                    fee_exit = eff_qty * exit_px * mult * fee_rate
                    sgn = 1.0 if t.side == "long" else -1.0
                    gross_pnl = sgn * (exit_px - entry_px) * eff_qty * mult
                    net_pnl = gross_pnl - float(t.fee_entry) - fee_exit
                    risk_amt = max(risk_dist * float(t.qty) * mult, EPS)
                    net_r = net_pnl / risk_amt
                    bars_held = _estimate_bars_held(t.entry_ts, now_utc, tf)

                    ledger_reason = "trail_stop" if (planned_stop and active_stop != planned_stop) else "stop"
                    led.record_trade_exit(
                        L.TradeExit(
                            trade_id=t.trade_id,
                            exit_ts=now_utc,
                            exit_price=exit_px,
                            exit_reason=ledger_reason,
                            planned_exit=None,
                            fee_exit=fee_exit,
                            funding_paid=0.0,
                            leg_exit_price=exit_px,
                        )
                    )
                    closed_tids.add(t.trade_id)

                    if short_sid in main_strategies:
                        close_notifs.append(
                            {
                                "schema": "main_close_notification/1",
                                "group_id": f"close:{t.trade_id}:{TRACKER._fmt_iso(now_utc)}",
                                "trade_id": t.trade_id,
                                "instrument_id": meta.instrument_id,
                                "symbol": meta.symbol,
                                "pair": t.pair,
                                "market": mkt,
                                "timeframe": tf,
                                "direction": t.side,
                                "selected_strategy_id": short_sid,
                                "short_strategy_ids": [short_sid],
                                "entry_price": round(entry_px, 6),
                                "exit_price": round(exit_px, 6),
                                "exit_reason": ledger_reason,
                                "exit_policy": exit_pol,
                                "net_r": round(float(net_r), 3),
                                "bars_held": bars_held,
                                "exit_ts": TRACKER._fmt_iso(now_utc),
                                "usdtry_rate": usdtry_rate if mkt == "bist" else None,
                                "source": "live_stop_watcher_15m",
                            }
                        )
                else:
                    sgn = 1.0 if t.side == "long" else -1.0
                    unreal_quote = sgn * (live_px - entry_px) * eff_qty * mult
                    notional_quote = eff_qty * live_px * mult
                    unreal_r = sgn * (live_px - entry_px) / risk_dist
                    unreal_pct = (sgn * (live_px - entry_px) / max(entry_px, EPS)) * 100.0
                    if mkt == "bist":
                        unreal_usd = (unreal_quote / usdtry_rate) if (usdtry_rate and usdtry_rate > 0) else None
                        notional_usd = (notional_quote / usdtry_rate) if (usdtry_rate and usdtry_rate > 0) else None
                    else:
                        unreal_usd = unreal_quote
                        notional_usd = notional_quote
                    upd: dict[str, Any] = {
                        "mark": round(live_px, 6),
                        "qty": round(eff_qty, 8),
                        "unrealized_r": round(float(unreal_r), 2),
                        "unrealized_pct": round(float(unreal_pct), 4),
                        "unrealized_pnl_usd": round(unreal_usd, 4) if unreal_usd is not None else None,
                        "unrealized_pnl_try": round(unreal_quote, 4) if mkt == "bist" else None,
                        "notional_usd": round(notional_usd, 4) if notional_usd is not None else None,
                        "usdtry_rate": usdtry_rate if mkt == "bist" else None,
                    }
                    if partial_taken:
                        upd["partial_taken"] = True
                    updated_open_by_tid[t.trade_id] = upd
        finally:
            led.close()

        # status.json atomik güncelle
        if status_doc and (closed_tids or updated_open_by_tid):
            new_positions: list[dict[str, Any]] = []
            for pos in status_doc.get("open_positions") or []:
                if not isinstance(pos, Mapping):
                    continue
                tid = int(pos["trade_id"]) if pos.get("trade_id") is not None else -1
                if tid in closed_tids:
                    continue
                p_copy = dict(pos)
                if tid in updated_open_by_tid:
                    p_copy.update(updated_open_by_tid[tid])
                new_positions.append(p_copy)
            status_doc["open_positions"] = new_positions
            status_doc["mark_ts"] = TRACKER._fmt_z(now_utc)
            status_doc["live_execution_disabled"] = True
            tmp = status_path.with_name(f".{status_path.name}.tmp.{os.getpid()}")
            tmp.write_text(json.dumps(status_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            os.replace(tmp, status_path)

        # Kapanış bildirimlerini notifications_main.jsonl'e yaz
        if close_notifs:
            notif_path.parent.mkdir(parents=True, exist_ok=True)
            with notif_path.open("a", encoding="utf-8") as fh:
                for rec in close_notifs:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

        if sync_dest_dir is not None and (closed_tids or updated_open_by_tid or close_notifs):
            SYNC.sync_readonly_copies(learner_dir, sync_dest_dir)

    return {
        "checked": checked,
        "closed": len(closed_tids),
        "updated_marks": len(updated_open_by_tid),
        "emitted_close_notifications": len(close_notifs),
        "updated_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SG-ML-Otonom 15dk Canlı Stop & Fiyat İzleyici")
    ap.add_argument("--learner-dir", type=Path, default=DEFAULT_LEARNER_DIR)
    ap.add_argument("--sync-dest", type=Path, default=None)
    ap.add_argument("--state-lock", type=Path, default=None)
    ap.add_argument("--mode", type=str, default="paper")
    args = ap.parse_args(list(argv) if argv is not None else None)

    res = run_live_stop_watch(
        learner_dir=args.learner_dir,
        sync_dest_dir=args.sync_dest,
        state_lock_path=args.state_lock,
        mode=args.mode,
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
