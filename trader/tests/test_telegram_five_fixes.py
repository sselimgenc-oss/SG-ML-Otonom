"""Telegram 5 düzeltme için kapsamlı ekran, buton ve okuyucu regresyon testleri.

Kapsam:
1. Bildirimler: strict JSON boolean notify ("false"/1/eksik/bozuk -> kapalı), kapalıyken sinyal/kapanış/stop-hedef
   açık görünmez, sistem uyarısı kontrolü yok, 32 paper strateji panodan takip edilir.
2. Sinyaller & Stratejiler: eksik dosya ("Sinyal kaynağı bulunamadı"), okunamayan ("Sinyal kaynağı okunamadı"),
   boş ("Yeni sinyal yok"), kısmen okunabilir (geçerli kayıt + uyarı), yanlış JSON türündeki tiers/strategies
   çökmez ve uyarı verir, kalıcı sinyal kimliği ve eski butonlar korunur.
3. Ana Menü & Piyasalar: eksik/geçersiz evrende metin ve görsel kartlarda "Kapsam doğrulanamadı" (0/0 yok),
   geçerli evrende toplam ve piyasa hedefleri aynı kaynaktan hesaplanır, mevcut tazelik kontrolleri korunur.
4. Sistem: last_successful_data_utc -> "Son başarılı veri", "Son tarama denemesi" ayrı, tazelikten zamanlayıcı
   çıkarımı ve 00:30 kaldırıldı -> doğrulanamıyorsa "Planlı tarama doğrulanamadı".
5. Geçmiş & Strateji Detayı: geçmiş sınırı uyarısı korunur; negatif R (Kayıp), 0 R (Başabaş), eksik R (R bilinmiyor)
   hem Geçmiş hem Strateji Detayı ekranlarında ayrı gösterilir.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from trader_core import ledger as L
from trader_core import panel_data as P
from trader_telegram.bot import ControlCenterBot
from trader_telegram.charts import render_home_card_png, render_markets_card_png
from trader_telegram.config import ControlCenterConfig
from trader_telegram.menus import (
    PREF_LABELS,
    PREF_SPECS,
    MenuRenderer,
    ReadOnlySnapshot,
    _signal_key,
    build_default_snapshot,
)
from trader_telegram.notifier import build_periodic_summary
from trader_telegram.reader import load_readonly_snapshot
from trader_telegram.state import BotStateStore

UTC = timezone.utc
REPO_TRADER = Path(__file__).resolve().parents[1]
FAKE_TOKEN = "123456:TEST_TOKEN_FIVE_FIXES"


class FakeTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any], Any]] = []

    def __call__(self, url: str, json: Any = None, timeout: Any = None, files: Any = None):
        method = url.rsplit("/", 1)[-1]
        self.calls.append((method, dict(json or {}), files))
        if method in ("sendPhoto", "editMessageMedia"):
            return 200, {"ok": True, "result": {"message_id": 101, "photo": [{"file_id": f"fid_{len(self.calls)}"}]}}
        if method == "sendMessage":
            return 200, {"ok": True, "result": {"message_id": 102}}
        return 200, {"ok": True, "result": True}


def _all_buttons(reply_markup: dict[str, Any] | None) -> list[tuple[str, str]]:
    kb = (reply_markup or {}).get("inline_keyboard") or []
    return [(str(b.get("text") or ""), str(b.get("callback_data") or "")) for row in kb for b in row]


def _cb_update(uid: int, data: str, ts: int, *, cfg: ControlCenterConfig) -> dict[str, Any]:
    return {
        "update_id": uid,
        "callback_query": {
            "id": f"cb-{uid}",
            "from": {"id": cfg.user_id},
            "message": {"message_id": 101, "date": ts, "chat": {"id": cfg.chat_id, "type": "private"}},
            "data": data,
        },
    }


def _last_screen_from_transport(tr: FakeTransport) -> tuple[str, list[tuple[str, str]]]:
    for method, payload, _ in reversed(tr.calls):
        if method == "editMessageMedia":
            media = payload.get("media") or {}
            text = str(media.get("caption") or "")
            return text, _all_buttons(payload.get("reply_markup"))
        if method in ("sendPhoto", "sendMessage", "editMessageText"):
            text = str(payload.get("caption") or payload.get("text") or "")
            return text, _all_buttons(payload.get("reply_markup"))
    raise AssertionError("Transport içinde ekran yanıtı bulunamadı")


def _make_cfg(
    tmp_path: Path,
    *,
    strategies_path: Path | None = None,
    universe_path: Path | None = None,
) -> ControlCenterConfig:
    ro = tmp_path / "ro_data"
    st = tmp_path / "tg_state"
    ro.mkdir(parents=True, exist_ok=True)
    st.mkdir(parents=True, exist_ok=True)
    return ControlCenterConfig(
        token=FAKE_TOKEN,
        chat_id=1001,
        user_id=1001,
        data_dir=ro,
        state_dir=st,
        strategies_path=strategies_path or (REPO_TRADER / "config" / "paper_strategies.json"),
        universe_path=universe_path or (REPO_TRADER / "config" / "universe.production.json"),
    )


def _sig_rec(sig_id: str, sym: str, strats: list[str], now: datetime, *, market: str = "crypto") -> dict[str, Any]:
    return {
        "schema": "main_signal_notification/1",
        "group_id": f"grp-{sig_id}",
        "selected_signal_id": sig_id,
        "decision_ts": (now - timedelta(minutes=15)).isoformat(),
        "expiry_ts": (now + timedelta(hours=4)).isoformat(),
        "instrument_id": f"BINANCE:{sym}",
        "market": market,
        "short_strategy_ids": strats,
        "selected_strategy_id": strats[0],
        "ml1_skor": 0.62,
        "payload": {
            "direction": "long",
            "timeframe": "4h",
            "signal_close": 100.0,
            "initial_stop": 95.0,
            "exit_policy": "EX-D",
        },
    }


def _create_closed_trades_ledger(path: Path, n_trades: int, now: datetime) -> None:
    led = L.open_ledger(str(path), "learner", clock=lambda: now)
    try:
        pvid = led.init_params(
            {
                "range_width_atr": 4.0,
                "vol_ratio_max": 1.5,
                "edge_zone_atr": 0.25,
                "pullback_ema": 50,
                "stop_buffer_atr": 0.3,
                "trail_atr": 3.0,
                "range_target_frac": 0.75,
                "rr_min": 1.5,
                "trigger_tf": "1h",
            },
            reason="test_five_fixes",
        )
        for i in range(1, n_trades + 1):
            exit_ts = now - timedelta(days=n_trades - i + 1)
            entry_ts = exit_ts - timedelta(hours=8)
            r_mult = 1.5 if i % 2 == 1 else -0.5
            did = led.record_decision(
                L.DecisionEvent(
                    bar_close_ts=entry_ts.replace(minute=0, second=0, microsecond=0),
                    trigger_tf="4h",
                    pair=f"SYM{i}USDT",
                    side="long",
                    setup="C10",
                    regime="trend_up",
                    atr_ratio=0.02,
                    rh=None,
                    rl=None,
                    rh_touches=0,
                    rl_touches=0,
                    features={"stop_dist_atr": 1.0, "atr_4h": 5.0, "atr_1h": 2.5},
                    planned_entry=100.0,
                    planned_stop=95.0,
                    planned_target=None,
                    param_version_id=pvid,
                    veto_status="not_evaluated",
                    veto_reason=None,
                    risk_allowed=True,
                    risk_reason="ok",
                    size_qty=20.0,
                    size_notional=2000.0,
                    size_margin=2000.0,
                    size_risk_amount=100.0,
                    leverage=1,
                    final_action="entered",
                    skip_reason=None,
                    ml_score=0.62,
                    arm_id="C10@4h",
                    session_tag="open",
                    source="arm",
                )
            )
            led.record_trade_entry(
                L.TradeEntry(
                    trade_id=i,
                    decision_id=did,
                    entry_ts=entry_ts,
                    entry_price=100.0,
                    qty=20.0,
                    leverage=1,
                    fee_entry=1.0,
                )
            )
            exit_px = 100.0 + (r_mult * 5.0)
            led.record_trade_exit(
                L.TradeExit(
                    trade_id=i,
                    exit_ts=exit_ts,
                    exit_price=exit_px,
                    exit_reason="target" if r_mult > 0 else "stop",
                    planned_exit=None,
                    fee_exit=1.0,
                    funding_paid=0.0,
                    leg_exit_price=exit_px,
                )
            )
    finally:
        led.close()


# ------------------------------------------------------------------
# 1) BİLDİRİMLER — strict boolean notify, kapalı kontroller, sistem uyarısı yok, 32 strateji pano
# ------------------------------------------------------------------
def test_notifications_strict_boolean_disabled_controls_and_32_strategies(tmp_path: Path):
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    ts = int(now.timestamp())

    # PREF_SPECS / PREF_LABELS: "10 Ana" ve "system_alerts" / "Sistem uyarısı" olmamalı
    assert all("10 Ana" not in lbl for _, lbl, _ in PREF_SPECS)
    assert all(k != "system_alerts" and "Sistem uyarısı" not in btn for k, _, btn in PREF_SPECS)
    assert all("10 Ana" not in lbl for _, lbl in PREF_LABELS)

    # 1a) Gerçek paper_strategies.json (32 strateji, notify: false) -> bot ekranı ve buton doğrulaması
    cfg = _make_cfg(tmp_path / "prod_off")
    notif_path = cfg.data_dir / "notifications_main.jsonl"
    notif_path.write_text("", encoding="utf-8")
    tr = FakeTransport()
    bot = ControlCenterBot(cfg, http_post=tr, now_fn=lambda: now)

    bot.process_updates([_cb_update(1, "m:notif", ts, cfg=cfg)])
    notif_text, notif_btns = _last_screen_from_transport(tr)
    btn_labels = [lbl for lbl, _ in notif_btns]
    btn_cbs = [cb for _, cb in notif_btns]

    assert "10 Ana" not in notif_text
    assert "Sistem uyarısı" not in notif_text
    assert all("Sistem uyarısı" not in lbl and cb != "a:nt:system_alerts" for lbl, cb in notif_btns)
    assert "Yeni sinyal: <b>Kapalı (gönderim kapalı)</b>" in notif_text
    assert "Stop / hedef: <b>Kapalı (gönderim kapalı)</b>" in notif_text
    assert "Sanal kapanış: <b>Kapalı (gönderim kapalı)</b>" in notif_text
    assert "Yeni sinyal: <b>Açık</b>" not in notif_text
    assert "Stop / hedef: <b>Açık</b>" not in notif_text
    assert "Sanal kapanış: <b>Açık</b>" not in notif_text
    assert "a:nt:signals" not in btn_cbs
    assert "a:nt:stop_target" not in btn_cbs
    assert "a:nt:closes" not in btn_cbs
    assert "a:nt:daily_summary" not in btn_cbs
    assert "a:nt:weekly_summary" not in btn_cbs
    assert all("Günlük özet" not in lbl and "Haftalık özet" not in lbl for lbl in btn_labels)
    assert "Strateji bildirimleri gönderilmiyor. 32 paper stratejiyi panodan takip edebilirsin." in notif_text

    # 32 strateji panodan takip edilebilir ve bildirim gönderimi kapalı kalır
    bot.process_updates([_cb_update(2, "m:str", ts, cfg=cfg)])
    str_text, _ = _last_screen_from_transport(tr)
    assert "32 Paper Stratejisi" in str_text
    assert "Sayfa 1/11" in str_text
    notif_path.write_text(json.dumps(_sig_rec("OFF-1", "BTCUSDT", ["C16"], now)) + "\n", encoding="utf-8")
    assert bot.notifier.poll_signal_notifications() == 0
    assert [c for c in tr.calls if c[0] == "sendMessage"] == []
    assert "10 Ana Strateji" not in build_periodic_summary(load_readonly_snapshot(cfg, now_fn=lambda: now), period="day")

    # 1b) notify: "false" (string!), notify: "true", notify: 1, eksik notify, bozuk JSON -> HEPSİ kapalı kalmalı!
    for label, raw_content in (
        ("str_false", json.dumps({"tiers": {"main": {"notify": "false", "strategies": ["C10"]}}})),
        ("str_true", json.dumps({"tiers": {"main": {"notify": "true", "strategies": ["C10"]}}})),
        ("int_one", json.dumps({"tiers": {"main": {"notify": 1, "strategies": ["C10"]}}})),
        ("missing_key", json.dumps({"tiers": {"main": {"strategies": ["C10"]}}})),
        ("corrupt_json", "{bozuk-json"),
    ):
        sub_dir = tmp_path / f"case_{label}"
        sp = sub_dir / "paper_strategies.json"
        sub_dir.mkdir(parents=True, exist_ok=True)
        sp.write_text(raw_content, encoding="utf-8")
        c_case = _make_cfg(sub_dir, strategies_path=sp)
        snap_case = load_readonly_snapshot(c_case, now_fn=lambda: now)
        assert snap_case.strategy_notifications_enabled is False, f"{label} kapalı olmalı"
        (c_case.data_dir / "notifications_main.jsonl").write_text("", encoding="utf-8")
        tr_c = FakeTransport()
        b_c = ControlCenterBot(c_case, http_post=tr_c, now_fn=lambda: now)
        b_c.notifier.poll_signal_notifications()
        (c_case.data_dir / "notifications_main.jsonl").write_text(
            json.dumps(_sig_rec(f"S-{label}", "BTCUSDT", ["C10"], now)) + "\n", encoding="utf-8"
        )
        assert b_c.notifier.poll_signal_notifications() == 0, f"{label} bildirim göndermemeli"

    # 1c) Yalnızca gerçek JSON boolean true ile etkinleşir
    sp_true = tmp_path / "case_bool_true" / "paper_strategies.json"
    sp_true.parent.mkdir(parents=True, exist_ok=True)
    sp_true.write_text(json.dumps({"tiers": {"main": {"notify": True, "strategies": ["C10"]}}}), encoding="utf-8")
    cfg_true = _make_cfg(sp_true.parent, strategies_path=sp_true)
    snap_true = load_readonly_snapshot(cfg_true, now_fn=lambda: now)
    assert snap_true.strategy_notifications_enabled is True
    tr_t = FakeTransport()
    bot_t = ControlCenterBot(cfg_true, http_post=tr_t, now_fn=lambda: now)
    bot_t.process_updates([_cb_update(10, "m:notif", ts, cfg=cfg_true)])
    t_text, t_btns = _last_screen_from_transport(tr_t)
    assert "Yeni sinyal: <b>Açık</b>" in t_text
    assert any(cb == "a:nt:signals" for _, cb in t_btns)


# ------------------------------------------------------------------
# 2) SİNYALLER VE STRATEJİLER — eksik/okunamayan/boş/kısmi dosya + yanlış tür tiers + eski butonlar
# ------------------------------------------------------------------
def test_signals_sources_invalid_tier_types_and_legacy_buttons(tmp_path: Path):
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    ts = int(now.timestamp())
    cfg = _make_cfg(tmp_path / "sig_run")
    tr = FakeTransport()
    bot = ControlCenterBot(cfg, http_post=tr, now_fn=lambda: now)

    # 2a) Eksik dosya -> "Sinyal kaynağı bulunamadı"
    bot.process_updates([_cb_update(1, "m:sig:all:1", ts, cfg=cfg)])
    txt_missing, _ = _last_screen_from_transport(tr)
    assert "Sinyal kaynağı bulunamadı" in txt_missing
    assert "Yeni sinyal yok" not in txt_missing

    # 2b) Okunabilir ve boş dosya -> "Yeni sinyal yok"
    notif_path = cfg.data_dir / "notifications_main.jsonl"
    notif_path.write_text("  \n", encoding="utf-8")
    bot.process_updates([_cb_update(2, "m:sig:all:1", ts, cfg=cfg)])
    txt_empty, _ = _last_screen_from_transport(tr)
    assert "Yeni sinyal yok" in txt_empty
    assert "Sinyal kaynağı bulunamadı" not in txt_empty
    assert "Sinyal kaynağı okunamadı" not in txt_empty

    # 2c) Tamamen bozuk/okunamayan JSON -> "Sinyal kaynağı okunamadı"
    notif_path.write_text("{corrupt-line\nnot-json\n", encoding="utf-8")
    bot.process_updates([_cb_update(3, "m:sig:all:1", ts, cfg=cfg)])
    txt_corrupt, _ = _last_screen_from_transport(tr)
    assert "Sinyal kaynağı okunamadı" in txt_corrupt
    assert "Yeni sinyal yok" not in txt_corrupt

    # 2d) Kısmen okunabilen dosya -> geçerli kaydı korur ve uyarı gösterir
    r1 = _sig_rec("SIG-ALPHA", "BTCUSDT", ["C10"], now)
    r2 = _sig_rec("SIG-BETA", "ETHUSDT", ["C14"], now)
    notif_path.write_text(json.dumps(r1) + "\n{bozuk-satir\n", encoding="utf-8")
    bot.process_updates([_cb_update(4, "m:sig:all:1", ts, cfg=cfg)])
    txt_partial, btns_partial = _last_screen_from_transport(tr)
    assert "BTCUSDT" in txt_partial
    assert "1 bozuk satır atlandı" in txt_partial
    assert any(cb.startswith("m:sigd:") for _, cb in btns_partial)

    # Valid JSON with a wrongly typed strategy list is corrupt too; later valid rows survive.
    malformed = _sig_rec("SIG-BAD", "DOGEUSDT", ["C10"], now)
    malformed["short_strategy_ids"] = 42
    notif_path.write_text("\n".join(map(json.dumps, (r1, malformed, r2))) + "\n", encoding="utf-8")
    bot.process_updates([_cb_update(5, "m:sig:all:1", ts, cfg=cfg)])
    txt_typed, _ = _last_screen_from_transport(tr)
    assert "BTCUSDT" in txt_typed and "ETHUSDT" in txt_typed
    assert "DOGEUSDT" not in txt_typed
    assert "1 bozuk satır atlandı" in txt_typed

    # 2e) Kalıcı sinyal kimliği & eski buton: sıra değişse de aynı sinyali açar; silinince aktif değil der
    notif_path.write_text(json.dumps(r1) + "\n" + json.dumps(r2) + "\n", encoding="utf-8")
    snap1 = load_readonly_snapshot(cfg, now_fn=lambda: now)
    alpha_sig = next(s for s in snap1.signals if s["symbol"] == "BTCUSDT")
    old_cb = f"m:sigd:{_signal_key(alpha_sig)}:all:1"

    notif_path.write_text(json.dumps(r2) + "\n" + json.dumps(r1) + "\n", encoding="utf-8")
    bot.process_updates([_cb_update(6, old_cb, ts, cfg=cfg)])
    txt_det, _ = _last_screen_from_transport(tr)
    assert "Kırılım-3" in txt_det or "C10" in txt_det
    assert "artık aktif değil" not in txt_det

    notif_path.write_text(json.dumps(r2) + "\n", encoding="utf-8")
    bot.process_updates([_cb_update(7, old_cb, ts, cfg=cfg)])
    txt_gone, _ = _last_screen_from_transport(tr)
    assert "artık aktif değil" in txt_gone

    # 2f) Yanlış JSON türündeki tiers (main/shadow/hidden_archive) -> çökmez, uyarı verir
    bad_strat_path = tmp_path / "bad_tiers.json"
    bad_strat_path.write_text(
        json.dumps(
            {
                "tiers": {
                    "main": ["C10", "C14"],
                    "shadow": "unexpected-string",
                    "hidden_archive": {"strategies": "not-a-list"},
                }
            }
        ),
        encoding="utf-8",
    )
    cfg_bad = _make_cfg(tmp_path / "bad_tiers_run", strategies_path=bad_strat_path)
    snap_bad = load_readonly_snapshot(cfg_bad, now_fn=lambda: now)
    assert snap_bad.main_strategies == ()
    assert snap_bad.shadow_strategies == ()
    assert snap_bad.hidden_strategies == ()
    assert snap_bad.strategy_notifications_enabled is False
    assert any("tiers.main" in w for w in snap_bad.system_warnings)
    assert any("tiers.shadow" in w for w in snap_bad.system_warnings)
    assert any("tiers.hidden_archive.strategies" in w for w in snap_bad.system_warnings)
    def_bad = build_default_snapshot(cfg_bad, now_fn=lambda: now)
    assert any("tiers.main" in w for w in def_bad.system_warnings)


# ------------------------------------------------------------------
# 3) ANA MENÜ VE PİYASALAR — eksik evrende "Kapsam doğrulanamadı", tek kaynak hedefler, tazelik koruması
# ------------------------------------------------------------------
def test_home_and_markets_missing_universe_and_unified_targets(tmp_path: Path):
    now = datetime(2026, 12, 17, 17, 0, tzinfo=UTC)
    ts = int(now.timestamp())

    # 3a) Eksik evren -> Ana Menü, Piyasalar, Sistem ve görsel kartlarda "Kapsam doğrulanamadı" (0/0 yok)
    missing_uni = tmp_path / "missing_universe.json"
    cfg_miss = _make_cfg(tmp_path / "miss_uni", universe_path=missing_uni)
    tr = FakeTransport()
    bot = ControlCenterBot(cfg_miss, http_post=tr, now_fn=lambda: now)

    bot.process_updates([_cb_update(1, "m:home", ts, cfg=cfg_miss)])
    home_text, _ = _last_screen_from_transport(tr)
    assert "Kapsam doğrulanamadı" in home_text
    assert "0/0 enstrüman güncel" not in home_text

    bot.process_updates([_cb_update(2, "m:mkt", ts, cfg=cfg_miss)])
    mkt_text, _ = _last_screen_from_transport(tr)
    assert "Kapsam doğrulanamadı" in mkt_text
    assert "0/0 enstrüman güncel" not in mkt_text

    bot.process_updates([_cb_update(3, "a:chart:mkt", ts, cfg=cfg_miss)])
    photo_calls = [c for c in tr.calls if c[0] == "sendPhoto"]
    assert len(photo_calls) == 1 and photo_calls[0][2] is not None

    snap_miss = load_readonly_snapshot(cfg_miss, now_fn=lambda: now)
    assert snap_miss.target_instruments == 0
    assert sum(snap_miss.market_targets.values()) == 0
    assert render_home_card_png(
        signals_count=0,
        open_count=0,
        fresh_instruments=0,
        target_instruments=0,
    ) is not None
    assert render_markets_card_png(
        snap_miss.market_targets,
        snap_miss.market_connected,
        snap_miss.market_notes,
        snap_miss.risk_pct_by_market,
    ) is not None

    # 3b) Geçerli evren -> toplam ve piyasa hedefleri aynı kaynaktan hesaplanır; 16 Aralık kopyası eski kalır
    cfg_real = _make_cfg(tmp_path / "real_uni")
    (cfg_real.data_dir / "multi_market_status.json").write_text(
        json.dumps(
            {
                "updated_at_utc": "2026-12-16T15:30:00+00:00",
                "markets": {
                    "bist": {
                        "status": "ok",
                        "updated": 30,
                        "target": 999,  # Evren varken buradaki farklı sayı hedefi bozmamalı
                        "fresh_ready_count": 30,
                        "latest_closed_bar_utc": "2026-12-16T15:10:00+00:00",
                        "last_attempt_utc": "2026-12-16T15:30:00+00:00",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    snap_real = load_readonly_snapshot(cfg_real, now_fn=lambda: now)
    assert snap_real.target_instruments == sum(snap_real.market_targets.values())
    assert snap_real.market_details["bist"]["target_count"] == snap_real.market_targets["bist"]
    assert snap_real.market_details["bist"]["is_outdated_copy"] is True
    assert snap_real.market_details["bist"]["fresh_count"] == 0
    assert snap_real.market_connected["bist"] is False


# ------------------------------------------------------------------
# 4) SİSTEM — "Son başarılı veri", ayrı "Son tarama denemesi", doğrulanmamış zamanlayıcı (00:30 yok)
# ------------------------------------------------------------------
def test_system_screen_successful_data_label_and_unverified_scheduler(tmp_path: Path):
    now = datetime(2026, 12, 17, 17, 0, tzinfo=UTC)
    ts = int(now.timestamp())
    cfg = _make_cfg(tmp_path / "sys_run")
    (cfg.data_dir / "crypto29_scan_state.json").write_text(
        json.dumps(
            {
                "freshness_ok": True,
                "fresh_4h_count": 35,
                "total_crypto": 35,
                "last_processed_4h_close_utc": "2026-12-17T16:00:00+00:00",
                "last_attempt_utc": "2026-12-17T16:10:00+00:00",
                "last_successful_data_utc": "2026-12-17T16:05:00+00:00",
            }
        ),
        encoding="utf-8",
    )
    snap = load_readonly_snapshot(cfg, now_fn=lambda: now)
    assert snap.next_scan_note == "Planlı tarama doğrulanamadı"
    assert "00:30" not in snap.next_scan_note

    tr = FakeTransport()
    bot = ControlCenterBot(cfg, http_post=tr, now_fn=lambda: now)
    bot.process_updates([_cb_update(1, "m:sys", ts, cfg=cfg)])
    sys_text, _ = _last_screen_from_transport(tr)
    assert "Son başarılı veri:" in sys_text
    assert "Son başarılı tarama:" not in sys_text
    assert "Son tarama denemesi:" in sys_text
    assert "Planlı tarama: Planlı tarama doğrulanamadı" in sys_text
    assert "00:30" not in sys_text


# ------------------------------------------------------------------
# 5) GEÇMİŞ & STRATEJİ DETAYI — geçmiş sınırı + negatif/sıfır/eksik R ayrımı
# ------------------------------------------------------------------
def test_history_and_strategy_detail_r_breakdown_and_limited_history(tmp_path: Path, monkeypatch):
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    ts = int(now.timestamp())

    # 5a) Negatif R (Kayıp), 0 R (Başabaş), eksik R (R bilinmiyor) — Geçmiş ve Strateji Detayı
    closed_samples = (
        {"pair": "LOSSUSDT", "strategy_id": "C10", "timeframe": "4h", "r_multiple": -0.75, "exit_reason": "stop", "exit_ts": (now - timedelta(hours=1)).isoformat()},
        {"pair": "FLATUSDT", "strategy_id": "C10", "timeframe": "4h", "r_multiple": 0.0, "exit_reason": "time_stop", "exit_ts": (now - timedelta(hours=2)).isoformat()},
        {"pair": "MISSUSDT", "strategy_id": "C10", "timeframe": "4h", "r_multiple": None, "exit_reason": "manual", "exit_ts": (now - timedelta(hours=3)).isoformat()},
    )
    snap_r = ReadOnlySnapshot(
        generated_at=now,
        last_scan_at=now,
        main_strategies=("C10",),
        closed_trades=closed_samples,
        closed_trades_truncated=True,
        closed_trades_limit=3,
        closed_trades_total=12,
        strategy_details={
            "C10": {
                "open": 0,
                "closed": 3,
                "net_r": -0.75,
                "avg_r": -0.375,
                "open_trades": [],
                "closed_trades": [
                    {"symbol": "LOSSUSDT", "timeframe": "4h", "r_multiple": -0.75, "exit_reason": "stop"},
                    {"symbol": "FLATUSDT", "timeframe": "4h", "r_multiple": 0.0, "exit_reason": "time_stop"},
                    {"symbol": "MISSUSDT", "timeframe": "4h", "r_multiple": None, "exit_reason": "manual"},
                ],
            }
        },
    )
    cfg_r = _make_cfg(tmp_path / "r_cases")
    tr_r = FakeTransport()
    bot_r = ControlCenterBot(cfg_r, http_post=tr_r, now_fn=lambda: now, snapshot_fn=lambda: snap_r)

    bot_r.process_updates([_cb_update(1, "m:hist:closed:1", ts, cfg=cfg_r)])
    hist_text, _ = _last_screen_from_transport(tr_r)
    assert "🔴 <b>LOSS</b>" in hist_text and "(Kayıp)" in hist_text
    assert "⚪ <b>FLAT</b>" in hist_text and "0,00 R (Başabaş)" in hist_text
    assert "⚪ <b>MISS</b>" in hist_text and "R bilinmiyor" in hist_text
    assert "Geçmiş sınırı: son 3 / 12 kapanan işlem gösterilir." in hist_text

    bot_r.process_updates([_cb_update(2, "m:strd:main:C10:1:1", ts, cfg=cfg_r)])
    strd_text, _ = _last_screen_from_transport(tr_r)
    assert "🔴 KAP. <b>LOSSUSDT</b>" in strd_text and "(Kayıp)" in strd_text
    assert "⚪ KAP. <b>FLATUSDT</b>" in strd_text and "0,00 R (Başabaş)" in strd_text
    assert "⚪ KAP. <b>MISSUSDT</b>" in strd_text and "R bilinmiyor" in strd_text

    # 5b) Gerçek ledger.sqlite ile sınırlı geçmiş (Performans + Geçmiş + Grafik caption)
    cfg_l = _make_cfg(tmp_path / "ledger_trunc")
    _create_closed_trades_ledger(cfg_l.data_dir / "ledger.sqlite", n_trades=8, now=now)
    monkeypatch.setattr(P, "CLOSED_MAX", 5)

    snap_l = load_readonly_snapshot(cfg_l, now_fn=lambda: now)
    assert snap_l.closed_trades_truncated is True
    assert snap_l.closed_trades_limit == 5
    assert snap_l.closed_trades_total == 8

    tr_l = FakeTransport()
    bot_l = ControlCenterBot(cfg_l, http_post=tr_l, now_fn=lambda: now, snapshot_fn=lambda: snap_l)
    bot_l.process_updates([_cb_update(1, "m:perf:all", ts, cfg=cfg_l)])
    perf_text, _ = _last_screen_from_transport(tr_l)
    assert "Geçmiş sınırı: son 5 / 8 kapanan işlem gösterilir." in perf_text

    bot_l.process_updates([_cb_update(2, "a:chart:perf:all", ts, cfg=cfg_l)])
    photo_calls = [c for c in tr_l.calls if c[0] == "sendPhoto"]
    assert len(photo_calls) == 1
    assert "Sınırlı geçmiş: son 5/8" in photo_calls[0][1]["caption"]
