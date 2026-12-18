#!/usr/bin/env python3
"""Kripto 29 -> 32 Strateji Sanal İşlem Takipçisi -> Telegram Salt-Okunur Kopya 4H Otomasyon Köprüsü.

Güvenlik ve Mimari İlkeler:
- Canlı/testnet emir gönderimi kesinlikle kilitlidir (LiveExecutionDisabledError).
- Araştırma holdout deposuna (faz_d_bars.sqlite) ASLA dokunmaz; ayrı paper_live_bars.sqlite kullanır.
- Yalnızca kesin kapanmış 4H+1D mumlar ve veri tazeliği doğrulandıktan sonra 32 strateji
  (5 Ana + 12 Gölge + 15 Gizli Arşiv) sanal işlem açar/kapatır.
- Yalnızca 5 Ana Strateji (C10, C14, C16, C20, C08) notifications_main.jsonl dosyasına giriş ve kapanış
  bildirimi yazar (group_id dedup); Gölge ve Gizli Arşiv ASLA bildirim üretmez.
- Ağ çekimi kilit dışında yapılır; .paper-state.lock yalnızca DB/JSON yazım aşamasında alınır.
- İşlem sonunda sync_panel_readonly ile salt-okunur kopyayı yeniler.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import importlib.util
import json
import math
import os
import sqlite3
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
_REPO_TRADER = _HERE.parent
_SRC_DIR = _REPO_TRADER / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import crypto29_auto_scanner as SCANNER  # noqa: E402
import live_paper_tracker as TRACKER  # noqa: E402
import sync_panel_readonly as SYNC  # noqa: E402
from trader_engine.errors import LiveExecutionDisabledError  # noqa: E402
from trader_engine.execution_guard import (  # noqa: E402
    assert_no_live_env_override,
    assert_supported_mode,
    block_live_entrypoint,
)
from trader_engine.instruments import AssetClass, load_universe_config  # noqa: E402
from trader_engine.marketdata.adapter import MarketBar  # noqa: E402
from trader_engine.swing import (  # noqa: E402
    CANDIDATE_IDS,
    NotificationStage,
    build_r21_timestamps,
    compute_market_feature_context,
    compute_r21_features,
    format_dry_run_telegram,
    group_multi_strategy_signals,
    load_paper_strategy_contract,
    scan_candidate_signals,
)
from trader_engine.swing.indicators import EPS, is_finite_num  # noqa: E402

UTC = timezone.utc
CANDIDATE_SHORT_TO_FULL = {cid.split("_", 1)[0]: cid for cid in CANDIDATE_IDS}
CANDIDATE_FULL_TO_SHORT = {cid: cid.split("_", 1)[0] for cid in CANDIDATE_IDS}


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


def _parse_iso(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


def _fmt_iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fmt_z(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _load_bars_from_paper_db(db_path: Path, instrument_id: str, timeframe: str, limit: int = 300) -> list[MarketBar]:
    con = sqlite3.connect(str(db_path))
    try:
        rows = con.execute(
            """
            SELECT instrument_id, provider, timeframe, open_ts, close_ts, available_ts,
                   open, high, low, close, volume, currency, adjustment_type, is_complete
            FROM market_bars
            WHERE instrument_id = ? AND timeframe = ? AND is_complete = 1
            ORDER BY close_ts DESC
            LIMIT ?
            """,
            (instrument_id, timeframe, int(limit)),
        ).fetchall()
    finally:
        con.close()

    rows.reverse()
    out: list[MarketBar] = []
    for r in rows:
        out.append(
            MarketBar(
                instrument_id=str(r[0]),
                provider=str(r[1]),
                timeframe=str(r[2]),
                open_ts=_parse_iso(str(r[3])),
                close_ts=_parse_iso(str(r[4])),
                available_ts=_parse_iso(str(r[5])),
                open=float(r[6]),
                high=float(r[7]),
                low=float(r[8]),
                close=float(r[9]),
                volume=float(r[10]),
                currency=str(r[11]),
                adjustment_type=str(r[12]),
                is_complete=bool(r[13]),
                quality_flags=(),
            )
        )
    return out


def _score_ml1_optional(features: Any, model_dict: Mapping[str, Any] | None) -> float | None:
    if not isinstance(model_dict, Mapping) or model_dict.get("trained") is False:
        return None
    spec = importlib.util.spec_from_file_location("faz_h_paper_runner", _HERE / "faz_h_paper_runner.py")
    if spec is None or spec.loader is None:
        return None
    mod = sys.modules.get("faz_h_paper_runner")
    if mod is None:
        mod = importlib.util.module_from_spec(spec)
        sys.modules["faz_h_paper_runner"] = mod
        spec.loader.exec_module(mod)
    return mod.score_features_from_model(features, model_dict)


def _read_existing_group_ids(jsonl_path: Path) -> set[str]:
    if not jsonl_path.is_file():
        return set()
    seen: set[str] = set()
    for line in jsonl_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, Mapping):
            gid = str(rec.get("group_id") or "").strip()
            if gid:
                seen.add(gid)
    return seen


def _scan_latest_main5_signals(
    *,
    bars_db_path: Path,
    universe_path: Path,
    contract: Mapping[str, Any],
    model_dict: Mapping[str, Any] | None,
    now_utc: datetime,
) -> list[dict[str, Any]]:
    """paper_live_bars.sqlite üzerindeki son kapanmış 4H barda yalnızca 5 Ana Stratejiyi tarar."""
    rules = contract["rules"]
    min_risk_atr = float(rules.get("min_risk_atr", 0.25))
    main_short_list: list[str] = list(contract["tiers"]["main"]["strategies"])
    main_full_ids = [CANDIDATE_SHORT_TO_FULL[s] for s in main_short_list if s in CANDIDATE_SHORT_TO_FULL]
    exit_policies = contract["exit_policies"]

    universe = load_universe_config(universe_path, allow_fixture=False)
    crypto_insts = [i for i in universe.instruments if i.active and i.asset_class == AssetClass.CRYPTO]

    bars_4h_map: dict[str, list[MarketBar]] = {
        inst.instrument_id: _load_bars_from_paper_db(bars_db_path, inst.instrument_id, "4h", limit=260)
        for inst in crypto_insts
    }
    notifications: list[dict[str, Any]] = []
    for inst in crypto_insts:
        bars_4h = bars_4h_map.get(inst.instrument_id, [])
        bars_1d = _load_bars_from_paper_db(bars_db_path, inst.instrument_id, "1d", limit=160)
        if len(bars_4h) < 205 or len(bars_1d) < 52:
            continue

        all_sigs = scan_candidate_signals(
            bars_4h,
            bars_1d,
            instrument_id=inst.instrument_id,
            timeframe="4h",
            allow_holdout=True,
            include_last_bar=True,
        )
        latest_idx = len(bars_4h) - 1
        raw_sigs = [
            s for s in all_sigs
            if int(s.get("bar_index", -1)) == latest_idx and str(s.get("strategy_id", "")) in main_full_ids
        ]
        valid_sigs: list[dict[str, Any]] = []
        for s in raw_sigs:
            entry_px = float(s["entry_price"])
            stop_px = float(s["initial_stop"])
            atr_val = float(s["entry_atr"])
            if not (is_finite_num(entry_px) and is_finite_num(stop_px) and is_finite_num(atr_val)) or atr_val <= 0:
                continue
            stop_dist = (entry_px - stop_px) if str(s.get("direction") or "long") == "long" else (stop_px - entry_px)
            if stop_dist <= 0 or (stop_dist / max(atr_val, EPS)) < min_risk_atr:
                continue
            short_sid = CANDIDATE_FULL_TO_SHORT.get(str(s["strategy_id"]), str(s["strategy_id"]))
            if short_sid not in main_short_list:
                continue
            valid_sigs.append({**s, "short_strategy_id": short_sid})

        if not valid_sigs:
            continue

        winner = valid_sigs[0]
        dts: datetime = winner["decision_ts"]
        groups = group_multi_strategy_signals(valid_sigs)
        grp = groups[0]
        exit_pol = exit_policies[winner["short_strategy_id"]]["crypto"]

        mctx = compute_market_feature_context(
            instrument_id=inst.instrument_id,
            direction=winner["direction"],
            decision_ts=dts,
            market="crypto",
            market_bars_by_inst=bars_4h_map,
        )
        fv = compute_r21_features(
            signal_id=winner["signal_id"],
            instrument_id=inst.instrument_id,
            timeframe="4h",
            direction=winner["direction"],
            decision_ts=dts,
            opens=[b.open for b in bars_4h],
            highs=[b.high for b in bars_4h],
            lows=[b.low for b in bars_4h],
            closes=[b.close for b in bars_4h],
            volumes=[b.volume for b in bars_4h],
            htf_closes=[b.close for b in bars_1d if b.close_ts <= dts],
            htf_highs=[b.high for b in bars_1d if b.close_ts <= dts],
            htf_lows=[b.low for b in bars_1d if b.close_ts <= dts],
            initial_stop=float(winner["initial_stop"]),
            estimated_cost_bps=24.0,
            benchmark_closes=mctx.benchmark_closes,
            sector_rs_value=mctx.sector_rs_value,
            universe_rs_percentile=mctx.universe_rs_percentile,
            index_trend_alignment=mctx.index_trend_alignment,
        )
        ml1_skor = _score_ml1_optional(fv, model_dict)

        ts_r21 = build_r21_timestamps(bar_close_ts=dts, timeframe="4h", notification_sent_ts=now_utc)
        stop_dist_w = abs(float(winner["entry_price"]) - float(winner["initial_stop"]))
        dry_payload = format_dry_run_telegram(
            stage=NotificationStage.ENTRY_READY,
            instrument_id=inst.instrument_id,
            strategy_id=",".join(grp.strategy_ids),
            strategy_version="2.1.0",
            timeframe="4h",
            direction=winner["direction"],
            signal_close=float(winner["entry_price"]),
            initial_stop=float(winner["initial_stop"]),
            entry_zone=(
                float(winner["entry_price"]) - 0.15 * stop_dist_w,
                float(winner["entry_price"]) + 0.25 * stop_dist_w,
            ),
            exit_policy=exit_pol,
            timestamps=ts_r21,
            reason=f"merged_{len(valid_sigs)}_signals:{grp.relation}",
            group_id=grp.group_id,
        )
        notifications.append(
            {
                "schema": "main_notification/1",
                "group_id": grp.group_id,
                "instrument_id": inst.instrument_id,
                "market": "crypto",
                "decision_ts": _fmt_iso(dts),
                "relation": grp.relation,
                "strategy_ids": list(grp.strategy_ids),
                "short_strategy_ids": [CANDIDATE_FULL_TO_SHORT.get(x, x) for x in grp.strategy_ids],
                "signal_ids": list(grp.signal_ids),
                "selected_signal_id": winner["signal_id"],
                "selected_strategy_id": winner["short_strategy_id"],
                "merged_count": len(valid_sigs),
                "ml1_skor": round(ml1_skor, 6) if (ml1_skor is not None and math.isfinite(ml1_skor)) else None,
                "payload": dry_payload,
            }
        )

    return notifications


def _update_status_heartbeat(status_path: Path, *, now_utc: datetime, bridge_info: Mapping[str, Any]) -> None:
    try:
        doc = json.loads(status_path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            doc = {}
    except (OSError, ValueError):
        doc = {
            "schema": "engine-status/1",
            "bot": "learner",
            "mode": "paper",
            "live_execution_disabled": True,
            "open_positions": [],
        }
    doc["loop_at"] = _fmt_z(now_utc)
    doc["mark_ts"] = _fmt_z(now_utc)
    doc["live_execution_disabled"] = True
    doc["crypto29_bridge"] = dict(bridge_info)
    status_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = status_path.with_name(f".{status_path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, status_path)


def run_bridge_cycle(
    *,
    universe_path: Path = SCANNER.DEFAULT_UNIVERSE_PATH,
    paper_strategies_path: Path = SCANNER.DEFAULT_PAPER_STRATEGIES_PATH,
    bars_db_path: Path = SCANNER.DEFAULT_PAPER_BARS_DB,
    learner_dir: Path = _REPO_TRADER / "var" / "learner",
    sync_dest_dir: Path | None = None,
    state_lock_path: Path | None = None,
    now_override: datetime | None = None,
    mode: str = "paper",
    http_get: Callable[..., tuple[int, Any]] = SCANNER._default_http_get,
) -> dict[str, Any]:
    """Tam 4H otomasyon döngüsü: Kripto 29 çek (kilitsiz) -> kilitli DB/tracker/state -> sync yenile."""
    assert_no_live_env_override(os.environ, context="crypto29_paper_bridge")
    if str(mode).strip().lower() in ("live", "testnet"):
        block_live_entrypoint(f"crypto29_paper_bridge mode={mode!r}")
    assert_supported_mode(mode, context="crypto29_paper_bridge")

    contract = load_paper_strategy_contract(paper_strategies_path)
    if contract.get("live_execution_disabled") is not True:
        raise LiveExecutionDisabledError("paper_strategies.json live_execution_disabled=True zorunludur")

    now_utc = (now_override or datetime.now(UTC)).astimezone(UTC)
    state_path = learner_dir / "crypto29_scan_state.json"
    lock_path = state_lock_path or (learner_dir / ".paper-state.lock")

    # 1. Ağ çekimi kilit dışında yapılır
    prefetched = SCANNER.fetch_crypto29_market_bars(
        universe_path=universe_path,
        now_utc=now_utc,
        http_get=http_get,
    )

    tracker_res: dict[str, Any] | None = None
    emitted_new = 0
    sync_res = None

    # 2. Yalnızca DB / JSON yazım aşamasında kilit alınır
    with _paper_state_lock(lock_path):
        scan_res = SCANNER.run_crypto29_cycle(
            universe_path=universe_path,
            paper_strategies_path=paper_strategies_path,
            bars_db_path=bars_db_path,
            state_path=state_path,
            now_override=now_utc,
            mode=mode,
            http_get=http_get,
            prefetched=prefetched,
            write_state=False,
        )

        if scan_res["freshness_ok"]:
            tracker_res = TRACKER.run_live_paper_step(
                bars_db_path=bars_db_path,
                universe_path=universe_path,
                paper_strategies_path=paper_strategies_path,
                learner_dir=learner_dir,
                markets=("crypto",),
                now_utc=now_utc,
                mode=mode,
                scan_new_signals=bool(scan_res["should_emit_signals"]),
                eligible_signal_instruments=scan_res["eligible_signal_instruments"],
            )
            emitted_new = int(tracker_res.get("emitted_entry_notifications", 0))

        # crypto29_scan_state.json yalnızca run_live_paper_step başarıyla bittikten sonra yazılır
        SCANNER.save_scan_state(state_path, scan_res["state_payload"])

        _update_status_heartbeat(
            learner_dir / "status.json",
            now_utc=now_utc,
            bridge_info={
                "fresh_4h_count": scan_res["fresh_4h_count"],
                "total_crypto": scan_res["total_crypto"],
                "freshness_ok": scan_res["freshness_ok"],
                "latest_4h_close_utc": scan_res["latest_4h_close_utc"],
                "emitted_new_signals": emitted_new,
                "errors": scan_res["errors"],
            },
        )

        if sync_dest_dir is not None:
            sync_res = SYNC.sync_readonly_copies(learner_dir, sync_dest_dir)

    return {
        "schema": "crypto29_paper_bridge/1",
        "run_at_utc": _fmt_iso(now_utc),
        "live_execution_disabled": True,
        "scan": scan_res,
        "paper_tracker": tracker_res,
        "emitted_new_signals": emitted_new,
        "synced": sync_res is not None,
        "sync_copied_count": len(sync_res["copied"]) if sync_res else 0,
    }


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Kripto 29 -> 32 Strateji Sanal İşlem -> Salt-Okunur Sync 4H Köprüsü")
    ap.add_argument("--universe", type=Path, default=SCANNER.DEFAULT_UNIVERSE_PATH)
    ap.add_argument("--paper-strategies", type=Path, default=SCANNER.DEFAULT_PAPER_STRATEGIES_PATH)
    ap.add_argument("--bars-db", type=Path, default=SCANNER.DEFAULT_PAPER_BARS_DB)
    ap.add_argument("--learner-dir", type=Path, default=_REPO_TRADER / "var" / "learner")
    ap.add_argument("--sync-dest", type=Path, default=None)
    ap.add_argument("--state-lock", type=Path, default=None)
    ap.add_argument("--mode", type=str, default="paper")
    args = ap.parse_args(list(argv) if argv is not None else None)

    res = run_bridge_cycle(
        universe_path=args.universe,
        paper_strategies_path=args.paper_strategies,
        bars_db_path=args.bars_db,
        learner_dir=args.learner_dir,
        sync_dest_dir=args.sync_dest,
        state_lock_path=args.state_lock,
        mode=args.mode,
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
