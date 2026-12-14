"""FAZ A + R1: Signal Only calisma sozlesmesi — 7 kavram ayriligi, AB08 27-alan sozlesmesi ve idempotent kayit."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .errors import EngineError
from .execution_guard import LiveExecutionDisabledError, assert_supported_mode
from .strategies.registry import is_archived_strategy

if TYPE_CHECKING:
    from .swing.exit_policies import ExitEvaluation, ExitPolicyCode, ExitState
    from .swing.features import LearningRecordLedger

_VALID_EXIT_POLICIES: frozenset[str] = frozenset({"EX-A", "EX-B", "EX-C", "EX-D", "EX-E", "EX-F", "EX-G"})


class SignalOnlyError(EngineError):
    """Signal Only hattinda sozlesme ihlali."""


class SignalLifecycleEvent(str, Enum):
    """AB08: Ileride Telegram ve ML tarafindan kullanilacak 12 yasam dongusu olayi."""

    WATCHLIST = "WATCHLIST"
    SETUP_FORMING = "SETUP_FORMING"
    BREAKOUT_ALERT = "BREAKOUT_ALERT"
    PULLBACK_ALERT = "PULLBACK_ALERT"
    RETEST_ALERT = "RETEST_ALERT"
    ENTRY_READY = "ENTRY_READY"
    ACTIVE = "ACTIVE"
    STOP_UPDATE = "STOP_UPDATE"
    PARTIAL_EXIT = "PARTIAL_EXIT"
    EXIT = "EXIT"
    INVALIDATED = "INVALIDATED"
    EXPIRED = "EXPIRED"


def make_signal_id(
    *,
    instrument_id: str,
    strategy_id: str,
    strategy_version: str,
    setup_id: str,
    direction: str,
    trigger_tf: str,
    decision_ts: datetime,
) -> str:
    """AB02: Deterministik ve yeniden baslatmaya dayanikli sinyal kimligi (7+ zorunlu alan)."""
    ts_iso = decision_ts.astimezone(timezone.utc).isoformat() if decision_ts.tzinfo else decision_ts.isoformat()
    raw = "|".join([
        str(instrument_id),
        str(strategy_id),
        str(strategy_version),
        str(setup_id),
        str(direction).lower(),
        str(trigger_tf).lower(),
        ts_iso,
    ])
    return f"sig-{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]}"


# 1. Ham teknik sinyal (AB08 27-alan sozlesmesi + geriye donuk uyumluluk)
@dataclass(frozen=True)
class RawTechnicalSignal:
    signal_id: str
    instrument_id: str
    timeframe: str
    setup: str
    side: str
    decision_ts: datetime
    signal_ts: datetime
    earliest_actionable_ts: datetime
    entry_price: float
    stop_price: float
    target_price: float | None = None          # Trailing cikislarda sabit hedef zorunlu degil
    strategy_name: str = ""
    htf_confirmed: bool = False
    metadata: Mapping[str, Any] = field(default_factory=dict)
    # --- AB08 genisletilmis sozlesme alanlari ---
    asset_class: str = "UNKNOWN"
    quote_currency: str = "UNKNOWN"
    strategy_id: str = ""
    strategy_version: str = "0.0.0"
    setup_id: str = ""
    direction: str = ""
    trigger_tf: str = ""
    higher_timeframes: tuple[str, ...] = ()
    available_ts: datetime | None = None
    created_ts: datetime | None = None
    expiry_ts: datetime | None = None
    planned_entry: float | None = None
    entry_zone: tuple[float, float] | None = None
    initial_stop: float | None = None
    exit_policy: str = "trailing"
    invalidation_price: float | None = None
    risk_distance: float | None = None
    quality_flags: tuple[str, ...] = ()
    ml_model_version: str | None = None
    ml_score: float | None = None
    rank_score: float | None = None
    parent_signal_id: str | None = None
    lifecycle_status: str = SignalLifecycleEvent.ENTRY_READY.value

    def __post_init__(self) -> None:
        # Geriye donuk alan eslestirmelerini tutarli hale getir
        if not self.strategy_id:
            object.__setattr__(self, "strategy_id", self.strategy_name or "unknown_strategy")
        if not self.strategy_name:
            object.__setattr__(self, "strategy_name", self.strategy_id)
        if not self.setup_id:
            object.__setattr__(self, "setup_id", self.setup)
        if not self.direction:
            object.__setattr__(self, "direction", self.side)
        if not self.trigger_tf:
            object.__setattr__(self, "trigger_tf", self.timeframe)
        if self.available_ts is None:
            object.__setattr__(self, "available_ts", self.decision_ts)
        if self.created_ts is None:
            object.__setattr__(self, "created_ts", self.signal_ts)
        if self.planned_entry is None:
            object.__setattr__(self, "planned_entry", self.entry_price)
        if self.initial_stop is None:
            object.__setattr__(self, "initial_stop", self.stop_price)
        if self.invalidation_price is None:
            object.__setattr__(self, "invalidation_price", self.initial_stop)
        if self.risk_distance is None:
            object.__setattr__(self, "risk_distance", abs(float(self.entry_price) - float(self.stop_price)))


# 2. Filtrelenmis sinyal
@dataclass(frozen=True)
class FilteredSignal:
    raw: RawTechnicalSignal
    passed: bool
    reject_reasons: tuple[str, ...] = ()
    risk_score: float | None = None
    calendar_status: str = "in_session"


# 3. ML degerlendirmeli sinyal
@dataclass(frozen=True)
class MLEvaluatedSignal:
    filtered: FilteredSignal
    ml_model_id: str | None = None
    ml_probability: float | None = None
    ml_expected_r: float | None = None
    rank_score: float | None = None
    rank_position: int | None = None
    ml_status: str = "inactive"


# 4. Bildirime uygun sinyal
@dataclass(frozen=True)
class NotifiableSignal:
    evaluated: MLEvaluatedSignal
    eligible: bool
    eligibility_reason: str = "ok"
    prepared_payload: Mapping[str, Any] = field(default_factory=dict)


# 5. Gonderilmis / hazirlanmis bildirim kaydi (FAZ A+B'de gercek Telegram cagrisi YOK)
@dataclass(frozen=True)
class DispatchedSignal:
    notifiable: NotifiableSignal
    dispatched_at: datetime
    channel: str = "telegram_dry_run"
    delivery_status: str = "prepared_not_sent"
    message_ref: str | None = None


# 6. Sanal pozisyon referansi (PaperBroker'dan ayri takip sozlesmesi)
@dataclass(frozen=True)
class VirtualPositionRef:
    virtual_id: str
    source_signal_id: str
    instrument_id: str
    quote_currency: str
    execution_profile: str
    opened_at: datetime
    entry_price: float
    qty: float
    status: str = "open"


# 7. Kullanicinin manuel islem kaydi
@dataclass(frozen=True)
class UserManualTradeRecord:
    manual_trade_id: str
    related_signal_id: str | None
    instrument_id: str
    side: str
    executed_at: datetime
    executed_price: float
    qty: float
    quote_currency: str
    notes: str = ""


def _serialize(obj: Any) -> Any:
    if isinstance(obj, datetime):
        return obj.astimezone(timezone.utc).isoformat() if obj.tzinfo else obj.isoformat()
    if isinstance(obj, Enum):
        return obj.value
    if hasattr(obj, "__dataclass_fields__"):
        return {k: _serialize(v) for k, v in asdict(obj).items()}
    if isinstance(obj, Mapping):
        return {str(k): _serialize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_serialize(x) for x in obj]
    return obj


class SignalStore:
    """Kalici JSONL sinyal kayit deposu (restart sonrasi signal_id tekrar korumasi dahil)."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._seen_signal_ids: set[str] = set()
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if rec.get("stage") == "raw":
                    sid = rec.get("signal_id")
                    if not sid and isinstance(rec.get("payload"), dict):
                        sid = rec["payload"].get("signal_id")
                    if sid:
                        self._seen_signal_ids.add(str(sid))

    def has_signal_id(self, signal_id: str) -> bool:
        return str(signal_id) in self._seen_signal_ids

    def load_all(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        out: list[dict[str, Any]] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                out.append(json.loads(line))
        return out

    def append(self, stage: str, payload: Any) -> None:
        sid = getattr(payload, "signal_id", None)
        if sid is None and isinstance(payload, Mapping):
            sid = payload.get("signal_id")
        record = {
            "stage": stage,
            "signal_id": sid,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "payload": _serialize(payload),
        }
        if stage == "raw" and sid:
            self._seen_signal_ids.add(str(sid))
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


class SignalOnlyPipeline:
    """Sinyal uretimi ve muhasebe/emir katmanini kesin olarak ayiran calisma hatti."""

    def __init__(
        self,
        *,
        mode: str = "signal_only",
        strategy_name: str | None = None,
        signal_producer: Callable[[Any, datetime], Sequence[RawTechnicalSignal]] | None = None,
        risk_filter: Callable[[RawTechnicalSignal], FilteredSignal] | None = None,
        ml_evaluator: Callable[[FilteredSignal], MLEvaluatedSignal] | None = None,
        store: SignalStore | None = None,
        allow_archived_explicit: bool = False,
        virtual_tracking_enabled: bool = False,
    ) -> None:
        self.mode = assert_supported_mode(mode, context="SignalOnlyPipeline")
        if strategy_name and is_archived_strategy(strategy_name) and not allow_archived_explicit:
            raise SignalOnlyError(
                f"arsivlenmis strateji ({strategy_name!r}) signal_only varsayilan stratejisi olamaz"
            )
        self.strategy_name = strategy_name
        self._producer = signal_producer
        self._risk_filter = risk_filter
        self._ml_evaluator = ml_evaluator
        self.store = store
        self.virtual_tracking_enabled = bool(virtual_tracking_enabled)
        from .swing.features import LearningRecordLedger
        self._seen_in_mem: set[str] = set()
        self._virtual_positions: list[VirtualPositionRef] = []
        self._virtual_exit_states: dict[str, dict[str, Any]] = {}
        self._manual_trades: list[UserManualTradeRecord] = []
        self.learning_ledger: LearningRecordLedger = LearningRecordLedger()

    def submit_real_order(self, *args: Any, **kwargs: Any) -> None:
        raise LiveExecutionDisabledError(
            "[SignalOnlyPipeline.submit_real_order] Signal Only modunda gercek emir gonderimi yasaktir"
        )

    def _is_duplicate(self, signal_id: str) -> bool:
        if signal_id in self._seen_in_mem:
            return True
        if self.store is not None and self.store.has_signal_id(signal_id):
            return True
        return False

    def run_cycle(self, market_snapshot: Any, *, decision_ts: datetime) -> dict[str, list[Any]]:
        """Tek karar dongusu. Strateji/uretici yoksa 0 sinyal doner (sessiz fallback YOK)."""
        if self._producer is None:
            return {"raw": [], "filtered": [], "evaluated": [], "notifiable": [], "dispatched": []}

        raw_list: list[RawTechnicalSignal] = []
        filtered_list: list[FilteredSignal] = []
        eval_list: list[MLEvaluatedSignal] = []
        notif_list: list[NotifiableSignal] = []
        disp_list: list[DispatchedSignal] = []

        for raw in self._producer(market_snapshot, decision_ts):
            if self._is_duplicate(raw.signal_id):
                continue
            self._seen_in_mem.add(raw.signal_id)
            raw_list.append(raw)
            if self.store:
                self.store.append("raw", raw)
            self.learning_ledger.record_raw(raw.signal_id, {
                "instrument_id": raw.instrument_id,
                "strategy_id": raw.strategy_id,
                "timeframe": raw.timeframe,
                "direction": raw.direction,
                "entry_price": raw.entry_price,
                "initial_stop": raw.initial_stop,
                "exit_policy": raw.exit_policy,
                "features_r21": raw.metadata.get("features_r21") if isinstance(raw.metadata, Mapping) else None,
            })

            flt = self._risk_filter(raw) if self._risk_filter else FilteredSignal(raw=raw, passed=True)
            filtered_list.append(flt)
            if self.store:
                self.store.append("filtered", flt)
            self.learning_ledger.record_tech_filtered(raw.signal_id, {
                "passed": bool(flt.passed),
                "reject_reasons": list(flt.reject_reasons),
                "calendar_status": flt.calendar_status,
            })

            if self._ml_evaluator is not None:
                ev = self._ml_evaluator(flt)
            else:
                # AB08: ML aktif degilse sahte skor uretilmez
                ev = MLEvaluatedSignal(
                    filtered=flt,
                    ml_model_id=None,
                    ml_probability=None,
                    ml_expected_r=None,
                    rank_score=None,
                    rank_position=None,
                    ml_status="inactive",
                )
            eval_list.append(ev)
            if self.store:
                self.store.append("ml_evaluated", ev)

            eligible = bool(flt.passed) and (ev.ml_status != "rejected")
            ml_active = ev.ml_status != "inactive"
            self.learning_ledger.record_ml_decision(
                raw.signal_id,
                ml_active=ml_active,
                accepted=eligible,
                ml_score=ev.ml_probability if ml_active else None,
                reason="ok" if eligible else ",".join(flt.reject_reasons or (ev.ml_status,)),
            )
            payload = {
                "signal_id": raw.signal_id,
                "instrument_id": raw.instrument_id,
                "asset_class": raw.asset_class,
                "quote_currency": raw.quote_currency,
                "strategy_id": raw.strategy_id,
                "strategy_version": raw.strategy_version,
                "setup_id": raw.setup_id,
                "direction": raw.direction,
                "trigger_tf": raw.trigger_tf,
                "higher_timeframes": list(raw.higher_timeframes),
                "planned_entry": raw.planned_entry,
                "initial_stop": raw.initial_stop,
                "target_price": raw.target_price,
                "exit_policy": raw.exit_policy,
                "lifecycle_status": raw.lifecycle_status,
                "ml_model_version": ev.ml_model_id,
                "ml_score": ev.ml_probability,
                "rank_score": ev.rank_score,
            }
            ntf = NotifiableSignal(
                evaluated=ev,
                eligible=eligible,
                eligibility_reason="ok" if eligible else ",".join(flt.reject_reasons or ("filtered_out",)),
                prepared_payload=payload,
            )
            notif_list.append(ntf)
            if self.store:
                self.store.append("notifiable", ntf)

            if eligible:
                dsp = DispatchedSignal(
                    notifiable=ntf,
                    dispatched_at=decision_ts,
                    channel="telegram_dry_run",
                    delivery_status="prepared_not_sent",
                )
                disp_list.append(dsp)
                if self.store:
                    self.store.append("dispatched", dsp)
                self.learning_ledger.record_telegram_dry_run(raw.signal_id, {
                    "channel": dsp.channel,
                    "delivery_status": dsp.delivery_status,
                    "dispatched_at": decision_ts.isoformat(),
                })

        return {
            "raw": raw_list,
            "filtered": filtered_list,
            "evaluated": eval_list,
            "notifiable": notif_list,
            "dispatched": disp_list,
        }

    def track_virtual_position(
        self,
        signal: NotifiableSignal,
        *,
        quote_currency: str,
        execution_profile: str,
        qty: float,
        opened_at: datetime,
        exit_policy: ExitPolicyCode | None = None,
        entry_bar_idx: int = 0,
        entry_atr: float | None = None,
        chandelier_n: float = 3.0,
        partial_r: float = 2.0,
        partial_frac: float = 0.40,
        time_stop_bars: int = 8,
        fixed_target_r: float = 2.0,
        counterfactual: bool = False,
    ) -> VirtualPositionRef:
        """Sinyalden bagimsiz, acikca tetiklenen sanal pozisyon + 7 cikis politikasi yasam dongusu kaydi."""
        raw = signal.evaluated.filtered.raw
        vref = VirtualPositionRef(
            virtual_id=f"virt-{raw.signal_id}",
            source_signal_id=raw.signal_id,
            instrument_id=raw.instrument_id,
            quote_currency=quote_currency,
            execution_profile=execution_profile,
            opened_at=opened_at,
            entry_price=raw.entry_price,
            qty=float(qty),
        )
        self._virtual_positions.append(vref)
        pol_str = exit_policy or (raw.exit_policy if raw.exit_policy in _VALID_EXIT_POLICIES else "EX-A")
        pol: ExitPolicyCode = pol_str  # type: ignore[assignment]
        direction = "short" if str(raw.direction or raw.side).lower() == "short" else "long"
        meta_atr = raw.metadata.get("atr14") if isinstance(raw.metadata, Mapping) else None
        eff_atr = float(entry_atr) if entry_atr is not None else (
            float(meta_atr) if meta_atr is not None else max(abs(raw.entry_price - raw.stop_price), 1e-6)
        )
        from .swing.exit_policies import init_exit_state
        ex_st = init_exit_state(
            policy=pol,
            direction=direction,  # type: ignore[arg-type]
            entry_price=raw.entry_price,
            entry_bar_idx=entry_bar_idx,
            entry_atr=eff_atr,
            initial_stop=raw.stop_price,
            chandelier_n=chandelier_n,
            partial_r=partial_r,
            partial_frac=partial_frac,
            time_stop_bars=time_stop_bars,
            fixed_target_r=fixed_target_r,
        )
        self._virtual_exit_states[vref.virtual_id] = {
            "ref": vref,
            "state": ex_st,
            "realized_r": 0.0,
            "closed_frac": 0.0,
            "counterfactual": bool(counterfactual or (not signal.eligible)),
            "events": [],
        }
        if self.store:
            self.store.append("virtual_position", vref)
        return vref

    def step_virtual_positions(
        self,
        bars_by_instrument: Mapping[str, Any],
        *,
        bar_idx: int,
        atr_by_instrument: Mapping[str, float] | None = None,
        close_exit_ref_by_instrument: Mapping[str, float] | None = None,
        confirmed_hl_by_instrument: Mapping[str, float] | None = None,
        confirmed_lh_by_instrument: Mapping[str, float] | None = None,
        htf_stage_invalid_by_instrument: Mapping[str, bool] | None = None,
    ) -> list[dict[str, Any]]:
        """Acik sanal pozisyonlari 7 bagimsiz cikis politikasiyla (EX-A..EX-G) gercek bar uzerinden ilerletir."""
        from .swing.exit_policies import evaluate_exit_bar
        events_out: list[dict[str, Any]] = []
        for vid, rec in list(self._virtual_exit_states.items()):
            ex_st: ExitState = rec["state"]
            if ex_st.remaining_qty_frac <= 0.0:
                continue
            ref: VirtualPositionRef = rec["ref"]
            bar = bars_by_instrument.get(ref.instrument_id)
            if bar is None:
                continue
            atr_val = (
                float(atr_by_instrument[ref.instrument_id])
                if (atr_by_instrument and ref.instrument_id in atr_by_instrument)
                else ex_st.entry_atr
            )
            ev: ExitEvaluation = evaluate_exit_bar(
                ex_st,
                bar_idx=bar_idx,
                bar_open=float(bar.open),
                bar_high=float(bar.high),
                bar_low=float(bar.low),
                bar_close=float(bar.close),
                atr14=atr_val,
                close_exit_ref=(close_exit_ref_by_instrument or {}).get(ref.instrument_id),
                confirmed_hl=(confirmed_hl_by_instrument or {}).get(ref.instrument_id),
                confirmed_lh=(confirmed_lh_by_instrument or {}).get(ref.instrument_id),
                htf_stage_invalid=bool((htf_stage_invalid_by_instrument or {}).get(ref.instrument_id, False)),
            )
            rec["state"] = ev.state
            if ev.action == "HOLD":
                continue

            ev_row: dict[str, Any] = {
                "virtual_id": vid,
                "signal_id": ref.source_signal_id,
                "instrument_id": ref.instrument_id,
                "policy": ev.state.policy,
                "action": ev.action,
                "exit_price": ev.exit_price,
                "closed_qty_frac": ev.closed_qty_frac,
                "active_stop": ev.state.active_stop,
                "remaining_qty_frac": ev.state.remaining_qty_frac,
                "reason": ev.reason,
                "bar_idx": bar_idx,
            }
            rec["events"].append(ev_row)
            events_out.append(ev_row)

            if ev.exit_price is not None and ev.closed_qty_frac > 0.0 and ex_st.risk_dist > 0.0:
                dir_sign = 1.0 if ex_st.direction == "long" else -1.0
                leg_r = dir_sign * (float(ev.exit_price) - ex_st.entry_price) / ex_st.risk_dist
                rec["realized_r"] += leg_r * float(ev.closed_qty_frac)
                rec["closed_frac"] += float(ev.closed_qty_frac)

            if self.store:
                self.store.append(f"virtual_{ev.action.lower()}", ev_row)

            if ev.action == "EXIT":
                outcome = {
                    "virtual_id": vid,
                    "signal_id": ref.source_signal_id,
                    "instrument_id": ref.instrument_id,
                    "policy": ev.state.policy,
                    "direction": ex_st.direction,
                    "entry_price": ex_st.entry_price,
                    "exit_price": ev.exit_price,
                    "r_multiple": round(float(rec["realized_r"]), 6),
                    "partial_taken": bool(ev.state.partial_taken),
                    "break_even_activated": bool(ev.state.break_even_activated),
                    "bars_held": bar_idx - ex_st.entry_bar_idx,
                    "reason": ev.reason,
                    "counterfactual": bool(rec["counterfactual"]),
                }
                self.learning_ledger.record_virtual_outcome(ref.source_signal_id, outcome)
                if self.store:
                    self.store.append("virtual_outcome", outcome)
                # VirtualPositionRef listesini kapali olarak guncelle
                for i, vp in enumerate(self._virtual_positions):
                    if vp.virtual_id == vid:
                        self._virtual_positions[i] = VirtualPositionRef(
                            virtual_id=vp.virtual_id,
                            source_signal_id=vp.source_signal_id,
                            instrument_id=vp.instrument_id,
                            quote_currency=vp.quote_currency,
                            execution_profile=vp.execution_profile,
                            opened_at=vp.opened_at,
                            entry_price=vp.entry_price,
                            qty=vp.qty,
                            status="closed",
                        )
                        break
        return events_out

    def export_virtual_states(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for vid, rec in self._virtual_exit_states.items():
            ref: VirtualPositionRef = rec["ref"]
            st: ExitState = rec["state"]
            out[vid] = {
                "ref": _serialize(ref),
                "state": {
                    "policy": st.policy,
                    "direction": st.direction,
                    "entry_price": st.entry_price,
                    "entry_bar_idx": st.entry_bar_idx,
                    "entry_atr": st.entry_atr,
                    "initial_stop": st.initial_stop,
                    "active_stop": st.active_stop,
                    "risk_dist": st.risk_dist,
                    "remaining_qty_frac": st.remaining_qty_frac,
                    "partial_taken": st.partial_taken,
                    "break_even_activated": st.break_even_activated,
                    "highest_since_entry": st.highest_since_entry,
                    "lowest_since_entry": st.lowest_since_entry,
                    "chandelier_n": st.chandelier_n,
                    "partial_r": st.partial_r,
                    "partial_frac": st.partial_frac,
                    "time_stop_bars": st.time_stop_bars,
                    "time_stop_min_atr": st.time_stop_min_atr,
                    "fixed_target_r": st.fixed_target_r,
                },
                "realized_r": rec["realized_r"],
                "closed_frac": rec["closed_frac"],
                "counterfactual": rec["counterfactual"],
                "events": list(rec["events"]),
            }
        return out

    def import_virtual_states(self, data: Mapping[str, Any]) -> None:
        from .swing.exit_policies import ExitState
        self._virtual_exit_states.clear()
        for vid, rec in data.items():
            r = rec["ref"]
            opened = datetime.fromisoformat(r["opened_at"])
            ref = VirtualPositionRef(
                virtual_id=r["virtual_id"],
                source_signal_id=r["source_signal_id"],
                instrument_id=r["instrument_id"],
                quote_currency=r["quote_currency"],
                execution_profile=r["execution_profile"],
                opened_at=opened,
                entry_price=float(r["entry_price"]),
                qty=float(r["qty"]),
                status=str(r.get("status", "open")),
            )
            st = ExitState(**rec["state"])
            self._virtual_exit_states[vid] = {
                "ref": ref,
                "state": st,
                "realized_r": float(rec.get("realized_r", 0.0)),
                "closed_frac": float(rec.get("closed_frac", 0.0)),
                "counterfactual": bool(rec.get("counterfactual", False)),
                "events": list(rec.get("events", [])),
            }

    def record_manual_trade(self, rec: UserManualTradeRecord) -> UserManualTradeRecord:
        self._manual_trades.append(rec)
        if rec.related_signal_id:
            self.learning_ledger.record_user_manual_trade(rec.related_signal_id, _serialize(rec))
        if self.store:
            self.store.append("user_manual_trade", rec)
        return rec
