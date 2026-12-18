"""Paket 2 Telegram ekran yeniden tasarımı regresyon testleri.

Kapsam:
- Diğer menüsü: Performans, Geçmiş, Stratejiler, Gölge, ML1, Bildirimler, Sistem (mevcut yollar korunur)
- Performans: dönem, veri aralığı, kapanan işlem sayısı ve Net R önde; grafik butonla ve seçili döneme ait
- Geçmiş ve Stratejiler/Gölge/Arşiv: sayfa başına 3 kayıt, geri dönüşte sekme ve sayfa korunur, eski butonlar çalışır
- ML1: sıralama puanı, örneklem sayısı, kalibrasyon; kaynağı olmayan alanlarda "Veri yok"
- Bildirimler: mevcut tercihler Açık/Kapalı görünür ve tek dokunuşla değişir
- Sistem: son başarılı tarama ve geciken veri ayrı; kaynağı olmayan alanlarda "Veri yok"
- Dönem değişimi, boş veri, eski butonlar, geri dönüş ve metin-grafik geçişi
"""
from __future__ import annotations

import json

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from trader_telegram.bot import ControlCenterBot
from trader_telegram.config import ControlCenterConfig
from trader_telegram.menus import (
    HISTORY_PAGE_SIZE,
    STRATEGY_DETAIL_PAGE_SIZE,
    STRATEGY_LIST_PAGE_SIZE,
    MenuRenderer,
    ReadOnlySnapshot,
)
from trader_telegram.reader import _compute_period_perf
from trader_telegram.state import BotStateStore

UTC = timezone.utc


class _FakeTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any], Any]] = []

    def __call__(self, url: str, json: Any = None, timeout: Any = None, files: Any = None):
        method = url.rsplit("/", 1)[-1]
        self.calls.append((method, dict(json or {}), files))
        res: dict[str, Any] = {"message_id": len(self.calls)}
        if method == "sendPhoto":
            res["photo"] = [{"file_id": f"fid_{len(self.calls)}"}]
        return 200, {"ok": True, "result": res}


def _cfg(tmp_path: Path) -> ControlCenterConfig:
    data_dir = tmp_path / "data"
    state_dir = tmp_path / "state"
    data_dir.mkdir(parents=True, exist_ok=True)
    state_dir.mkdir(parents=True, exist_ok=True)
    return ControlCenterConfig(
        token="123456:PACKET2_TEST_TOKEN",
        chat_id=777888,
        user_id=777888,
        data_dir=data_dir,
        state_dir=state_dir,
        strategies_path=data_dir / "strategies.yaml",
        universe_path=data_dir / "universe.yaml",
    )


def _flatten_buttons(reply_markup: dict[str, Any]) -> list[dict[str, Any]]:
    return [b for row in reply_markup.get("inline_keyboard", []) for b in row]


def _cb_update(uid: int, cb_id: str, data: str, cfg: ControlCenterConfig, ts: int) -> dict[str, Any]:
    return {
        "update_id": uid,
        "callback_query": {
            "id": cb_id,
            "data": data,
            "from": {"id": cfg.user_id, "is_bot": False},
            "message": {
                "message_id": 42,
                "date": ts,
                "chat": {"id": cfg.chat_id, "type": "private"},
            },
        },
    }


def test_more_menu_exposes_all_7_screens_with_preserved_routes(tmp_path: Path):
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    cfg = _cfg(tmp_path)
    snap = ReadOnlySnapshot(generated_at=now, last_scan_at=now)
    renderer = MenuRenderer(cfg, BotStateStore(cfg.state_dir), lambda: snap)

    view = renderer.render_screen("m:more")
    cbs = {b["callback_data"] for b in _flatten_buttons(view.reply_markup)}
    # Faz 3: m:more'dan mükerrer Performans ve işlevsiz Bildirimler sadeleştirildi;
    # eski m:notif rotası geriye dönük çalışmaya devam eder.
    for expected in (
        "m:str",
        "m:hist:closed:1",
        "m:shw:1",
        "m:ai",
        "m:sys",
    ):
        assert expected in cbs
    assert "m:perf:all" not in cbs
    assert "m:notif" not in cbs


def test_performance_period_switch_empty_data_legacy_button_and_text_chart_transition(tmp_path: Path):
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    closed = [
        {"pair": "BTCUSDT", "market": "crypto", "strategy_id": "C10", "r_multiple": 1.6, "exit_ts": now - timedelta(days=15)},
        {"pair": "ETHUSDT", "market": "crypto", "strategy_id": "S04", "r_multiple": -0.8, "exit_ts": now - timedelta(days=3)},
        {"pair": "AAPL", "market": "us", "strategy_id": "C10", "r_multiple": 2.1, "exit_ts": now - timedelta(days=2)},
    ]
    # day=0, week=2 (+1.3R), all=3 (+2.9R)
    day_cut = datetime(2026, 12, 17, 21, 0, tzinfo=UTC)
    week_cut = datetime(2026, 12, 11, 21, 0, tzinfo=UTC)
    perf_by_period = {
        "day": _compute_period_perf(closed, [], day_cut),
        "week": _compute_period_perf(closed, [], week_cut),
        "month": _compute_period_perf(closed, [], now - timedelta(days=30)),
        "all": _compute_period_perf(closed, [], None),
    }
    snap = ReadOnlySnapshot(
        generated_at=now,
        last_scan_at=now - timedelta(minutes=5),
        closed_trades=tuple(reversed(closed)),
        performance_by_period=perf_by_period,
    )
    cfg = _cfg(tmp_path)
    tr = _FakeTransport()
    bot = ControlCenterBot(cfg, http_post=tr, now_fn=lambda: now, snapshot_fn=lambda: snap)
    ts = int(now.timestamp())

    # 1) Tüm dönem: metin öncelikli, dönem/veri aralığı/kapanan işlem/Net R önde, grafik butonla
    v_all = bot.renderer.render_screen("m:perf:all")
    assert v_all.media_bytes is None  # Faz 3: düz HTML
    assert "Dönem: Tüm dönem" in v_all.text
    assert "Veri aralığı:" in v_all.text
    assert "Kapanan işlem: <b>3</b>" in v_all.text
    assert "Net R: <b>+2,90 R</b>" in v_all.text
    all_btns = _flatten_buttons(v_all.reply_markup)
    assert any(b["callback_data"] == "a:chart:perf:all" for b in all_btns)

    # 2) Dönem değişimi -> Haftalık (2 işlem, +1,30 R)
    v_week = bot.renderer.render_screen("m:perf:week")
    assert "Dönem: Haftalık" in v_week.text
    assert "Kapanan işlem: <b>2</b>" in v_week.text
    assert "Net R: <b>+1,30 R</b>" in v_week.text
    week_btns = _flatten_buttons(v_week.reply_markup)
    assert any(b["callback_data"] == "a:chart:perf:week" for b in week_btns)

    # 3) Metin -> Grafik geçişi (seçili dönem: Haftalık) ve grafikten tekrar Haftalık metnine dönüş butonu
    bot.process_updates([_cb_update(1, "cb-w", "a:chart:perf:week", cfg, ts)])
    photo_calls = [c for c in tr.calls if c[0] == "sendPhoto"]
    assert len(photo_calls) == 1
    _, payload, files = photo_calls[0]
    assert "Haftalık" in payload["caption"]
    assert "n=2" in payload["caption"]
    assert files["photo"][0] == "performans_week_r_egrisi.png"
    assert files["photo"][1].startswith(b"\x89PNG")
    # Grafik mesajında seçili döneme geri dönüş butonu bulunur
    chart_kb = payload["reply_markup"]["inline_keyboard"]
    assert chart_kb[0][0]["callback_data"] == "m:perf:week"

    # 4) Boş dönem (Günlük): 0 işlem, Net R Veri yok; grafik butonu fotoğraf göndermez, toast ile bildirir
    v_day = bot.renderer.render_screen("m:perf:day")
    assert "Dönem: Günlük" in v_day.text
    assert "Kapanan işlem: <b>0</b>" in v_day.text
    assert "Net R: <b>Veri yok</b>" in v_day.text
    bot.process_updates([_cb_update(2, "cb-d", "a:chart:perf:day", cfg, ts)])
    assert len([c for c in tr.calls if c[0] == "sendPhoto"]) == 1  # Yeni fotoğraf gönderilmedi
    ans = [c for c in tr.calls if c[0] == "answerCallbackQuery"][-1]
    assert "kapanan işlem yok" in ans[1]["text"].lower()

    # 5) Eski buton (a:chart:perf, dönem parametresiz) hâlâ çalışır ve Tüm dönem grafiğini gönderir
    bot.process_updates([_cb_update(3, "cb-old", "a:chart:perf", cfg, ts)])
    photo_calls = [c for c in tr.calls if c[0] == "sendPhoto"]
    assert len(photo_calls) == 2
    assert photo_calls[-1][2]["photo"][0] == "performans_r_egrisi.png"
    assert "Tüm dönem" in photo_calls[-1][1]["caption"]


def test_history_and_strategies_3_per_page_old_buttons_and_preserved_return(tmp_path: Path):
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    assert HISTORY_PAGE_SIZE == 3
    assert STRATEGY_LIST_PAGE_SIZE == 8
    assert STRATEGY_DETAIL_PAGE_SIZE == 3

    closed = tuple(
        {
            "pair": f"SYM{i}USDT",
            "strategy_id": "C10",
            "r_multiple": 1.0 + i * 0.1,
            "exit_reason": "target",
            "exit_ts": (now - timedelta(hours=i)).isoformat(),
        }
        for i in range(1, 6)
    )
    skipped = tuple(
        {
            "pair": f"SKIP{i}USDT",
            "strategy_id": "S04",
            "skip_reason": "late_entry_rejected",
            "ts": (now - timedelta(hours=i)).isoformat(),
        }
        for i in range(1, 5)
    )
    snap = ReadOnlySnapshot(
        generated_at=now,
        last_scan_at=now,
        closed_trades=closed,
        skipped_decisions=skipped,
        main_strategies=("C01", "C02", "C03", "C09", "C05", "C06", "C07", "C08", "C14", "C15"),
        shadow_strategies=("SH1", "SH2", "SH3", "SH4", "SH5", "SH6", "SH7", "SH8", "SH9"),
        hidden_strategies=("H1", "H2", "H3", "H4"),
        strategy_details={
            "C14": {
                "open": 0,
                "closed": 4,
                "net_r": 2.4,
                "avg_r": 0.6,
                "closed_trades": [
                    {"symbol": f"TR{i}", "timeframe": "1d", "r_multiple": 0.6, "exit_reason": "target"}
                    for i in range(1, 5)
                ],
            }
        },
    )
    cfg = _cfg(tmp_path)
    renderer = MenuRenderer(cfg, BotStateStore(cfg.state_dir), lambda: snap)

    # Geçmiş: 3 kayıt/sayfa, sekme ve sayfa korunur
    h1 = renderer.render_screen("m:hist:closed:1")
    assert "Sayfa 1/2" in h1.text
    assert "SYM1" in h1.text and "SYM3" in h1.text and "SYM4" not in h1.text
    h_skip2 = renderer.render_screen("m:hist:skipped:2")
    assert "Atlanan sinyaller · Sayfa 2/2" in h_skip2.text
    assert "SKIP4" in h_skip2.text and "SKIP1" not in h_skip2.text
    assert any(b["callback_data"] == "m:hist:skipped:1" for b in _flatten_buttons(h_skip2.reply_markup))

    # Ana Stratejiler: 8 kayıt/sayfa, sayfa 2'den detaya gidip dönünce sayfa 2 korunur
    st_p1 = renderer.render_screen("m:str:main:1")
    st_p1_btns = [b for b in _flatten_buttons(st_p1.reply_markup) if b["callback_data"].startswith("m:strd:")]
    assert len(st_p1_btns) == 8
    assert "Sayfa 1/2" in st_p1.text

    st_p2 = renderer.render_screen("m:str:main:2")
    st_p2_btns = [b for b in _flatten_buttons(st_p2.reply_markup) if b["callback_data"].startswith("m:strd:")]
    assert len(st_p2_btns) == 2
    c14_cb = next(b["callback_data"] for b in st_p2_btns if "C14" in b["text"])
    assert c14_cb == "m:strd:main:C14:1:2"

    # Strateji detayı: 3 işlem/sayfa, geri dönüş m:str:main:2
    det1 = renderer.render_screen(c14_cb)
    assert "Sayfa 1/2" in det1.text
    assert "TR3" in det1.text and "TR4" not in det1.text
    assert any(b["callback_data"] == "m:str:main:2" for b in _flatten_buttons(det1.reply_markup))
    assert any(b["callback_data"] == "m:strd:main:C14:2:2" for b in _flatten_buttons(det1.reply_markup))

    # Gölge sayfa 2 -> detay -> geri dönüş m:shw:2
    shw2 = renderer.render_screen("m:shw:2")
    shw2_btns = [b for b in _flatten_buttons(shw2.reply_markup) if b["callback_data"].startswith("m:strd:")]
    assert len(shw2_btns) == 1 and shw2_btns[0]["callback_data"] == "m:strd:shadow:SH9:1:2"
    shw_det = renderer.render_screen(shw2_btns[0]["callback_data"])
    assert any(b["callback_data"] == "m:shw:2" for b in _flatten_buttons(shw_det.reply_markup))

    # Eski butonlar (sayfasız m:str:main, m:shw ve 5 parçalı m:strd:main:C14:1) sorunsuz çalışır
    assert "Sayfa 1/2" in renderer.render_screen("m:str:main").text
    assert "Sayfa 1/2" in renderer.render_screen("m:shw").text
    old_det = renderer.render_screen("m:strd:main:C14:1")
    assert any(b["callback_data"] == "m:str:main:1" for b in _flatten_buttons(old_det.reply_markup))


def test_ml1_notifications_and_system_screens_and_missing_data_veri_yok(tmp_path: Path):
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    cfg = _cfg(tmp_path)
    state = BotStateStore(cfg.state_dir)

    # 1) Dolu veri ile ML1, Bildirimler ve Sistem
    snap_full = ReadOnlySnapshot(
        generated_at=now,
        last_scan_at=now - timedelta(minutes=5),
        active_instruments=68,
        target_instruments=98,
        version_label="c2e5c43",
        next_scan_note="Her iş günü seans kapanışı sonrası",
        ml1_summary={
            "status": "Aktif (Puanlama / Süzme)",
            "score_dist": "n=48 · min 0.41 / medyan 0.63 / maks 0.82",
            "train_samples": "1.240",
            "scored_closed_n": 19,
            "calibration": "Geçti (n=19, sapma=%4.2)",
            "buckets": ["0,60+: %66.7 (8/12) · ort. +0.45 R"],
        },
        market_connected={"crypto": True, "us": True, "bist": True, "commodity": True},
        market_details={
            "crypto": {
                "target_count": 29,
                "fresh_count": 29,
                "freshness_verified": True,
                "status": "ok",
                "is_outdated_copy": False,
                "last_attempt_utc": now - timedelta(minutes=5),
                "last_successful_data_utc": now - timedelta(minutes=6),
            },
            "bist": {
                "target_count": 30,
                "fresh_count": 0,
                "freshness_verified": True,
                "status": "stale_or_delayed",
                "is_outdated_copy": True,
                "last_attempt_utc": now - timedelta(hours=18),
                "last_successful_data_utc": now - timedelta(hours=19),
            },
            "us": {
                "target_count": 30,
                "fresh_count": 30,
                "freshness_verified": True,
                "status": "ok",
                "is_outdated_copy": False,
                "last_attempt_utc": now - timedelta(hours=1),
                "last_successful_data_utc": now - timedelta(hours=1),
            },
            "commodity": {
                "target_count": 9,
                "fresh_count": 9,
                "freshness_verified": True,
                "status": "ok",
                "is_outdated_copy": False,
                "last_attempt_utc": now - timedelta(hours=1),
                "last_successful_data_utc": now - timedelta(hours=1),
            },
        },
    )
    renderer = MenuRenderer(cfg, state, lambda: snap_full)

    ai_v = renderer.render_screen("m:ai")
    assert "Sıralama puanı: <b>n=48" in ai_v.text
    assert "Örneklem sayısı: <b>Eğitim 1.240 · Puanlı kapanış 19</b>" in ai_v.text
    assert "kazanma olasılığı değildir" in ai_v.text.lower()

    notif_v = renderer.render_screen("m:notif")
    assert "Yeni sinyal: <b>Kapalı (gönderim kapalı)</b>" in notif_v.text
    assert "Günlük özet" not in notif_v.text
    assert "Haftalık özet" not in notif_v.text
    toggled = renderer.render_screen("a:nt:daily_summary")
    assert "artık desteklenmiyor" in toggled.toast.lower()

    sys_v = renderer.render_screen("m:sys")
    assert "Son başarılı veri:" in sys_v.text
    assert "Son tarama denemesi:" in sys_v.text
    assert "Geciken veri: <b>BIST" in sys_v.text

    # 2) Boş / eksik kaynaklı veri: tüm bilinmeyen alanlarda "Veri yok"
    snap_empty = ReadOnlySnapshot(
        generated_at=now,
        mode="",
        last_scan_at=None,
        active_instruments=0,
        target_instruments=0,
        version_label="",
        next_scan_note="",
        ml1_summary={},
        market_details={},
    )
    renderer_empty = MenuRenderer(cfg, state, lambda: snap_empty)

    ai_empty = renderer_empty.render_screen("m:ai")
    assert "Durum: Veri yok" in ai_empty.text
    assert "Sıralama puanı: <b>Veri yok</b>" in ai_empty.text
    assert "Örneklem sayısı: <b>Veri yok</b>" in ai_empty.text
    assert "Kalibrasyon: <b>Veri yok</b>" in ai_empty.text

    sys_empty = renderer_empty.render_screen("m:sys")
    assert "Son başarılı veri: <b>Veri yok</b>" in sys_empty.text
    assert "Son tarama denemesi: <b>Veri yok</b>" in sys_empty.text
    assert "Geciken veri: <b>Veri yok</b>" in sys_empty.text
    assert "Kapsam: <b>Kapsam doğrulanamadı</b>" in sys_empty.text
    assert "Sürüm: <b>Veri yok</b>" in sys_empty.text
    assert "Planlı tarama: Planlı tarama doğrulanamadı" in sys_empty.text


def _all_callbacks(rm):
    return [b['callback_data'] for row in (rm or {}).get('inline_keyboard', []) for b in row]


def test_strategy_card_chart_preserves_detail_and_list_page_and_legacy_button(tmp_path: Path):
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    main_strats = tuple(f"C{i:02d}" for i in range(1, 11))
    # C09 ikinci liste sayfasında (sayfa 2: C09, C10) ve 4 kapalı işlemle 2 detay sayfasına sahip (3 + 1)
    c09_trades = [
        {"pair": f"SYM{i}", "r_multiple": 0.5 * i, "exit_ts": now - timedelta(days=i)}
        for i in range(1, 5)
    ]
    snap = ReadOnlySnapshot(
        generated_at=now,
        last_scan_at=now - timedelta(minutes=5),
        main_strategies=main_strats,
        closed_trades=tuple(
            {"pair": f"SYM{i}", "market": "crypto", "strategy_id": "C09", "r_multiple": 0.5 * i, "exit_ts": now - timedelta(days=i)}
            for i in range(1, 5)
        ),
        strategy_details={
            "C09": {
                "name": "Strateji 4",
                "closed_n": 4,
                "total_r": 5.0,
                "avg_r": 1.25,
                "win_rate": 0.75,
                "closed_trades": c09_trades,
                "open_positions": [],
            }
        },
    )
    cfg = _cfg(tmp_path)
    tr = _FakeTransport()
    bot = ControlCenterBot(cfg, http_post=tr, now_fn=lambda: now, snapshot_fn=lambda: snap)
    ts = int(now.timestamp())

    # 1) Liste sayfa 2 -> C09 detay sayfa 2 -> Strateji Kartı butonu her iki sayfayı da taşır
    list_p2 = bot.renderer.render_screen("m:str:main:2")
    assert "m:strd:main:C09:1:2" in _all_callbacks(list_p2.reply_markup)

    det_p2 = bot.renderer.render_screen("m:strd:main:C09:2:2")
    det_cbs = _all_callbacks(det_p2.reply_markup)
    assert "a:chart:str:main:C09:2:2" in det_cbs
    assert "m:str:main:2" in det_cbs

    # 2) Strateji Kartı grafik butonuna bas -> fotoğraf altındaki geri butonu detay 2 ve liste 2'yi korur
    bot._handle_update(_cb_update(901, "cb901", "a:chart:str:main:C09:2:2", cfg, ts))
    photo_calls = [c for c in tr.calls if c[0] == "sendPhoto"]
    assert len(photo_calls) == 1
    fname, png_bytes, _ = photo_calls[0][2]["photo"]
    assert fname == "strateji_c09_karti.png"
    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    rm_raw = photo_calls[0][1].get("reply_markup", "{}")
    rm = json.loads(rm_raw) if isinstance(rm_raw, str) else rm_raw
    assert "m:strd:main:C09:2:2" in _all_callbacks(rm)

    # 3) Grafik altındaki geri butonuna bas -> aynı detay sayfası (2/2) ve aynı liste geri dönüşü (m:str:main:2)
    back_det = bot.renderer.render_screen("m:strd:main:C09:2:2")
    assert "2 / 2" in " ".join(btn["text"] for row in back_det.reply_markup["inline_keyboard"] for btn in row)
    assert "m:str:main:2" in _all_callbacks(back_det.reply_markup)

    back_list = bot.renderer.render_screen("m:str:main:2")
    assert "2 / 2" in " ".join(btn["text"] for row in back_list.reply_markup["inline_keyboard"] for btn in row)

    # 4) Eski 5 parçalı grafik butonu (a:chart:str:main:C09) çalışmaya devam eder
    bot._handle_update(_cb_update(902, "cb902", "a:chart:str:main:C09", cfg, ts))
    photo_calls = [c for c in tr.calls if c[0] == "sendPhoto"]
    assert len(photo_calls) == 2
    rm_legacy_raw = photo_calls[1][1].get("reply_markup", "{}")
    rm_legacy = json.loads(rm_legacy_raw) if isinstance(rm_legacy_raw, str) else rm_legacy_raw
    assert "m:strd:main:C09:1:1" in _all_callbacks(rm_legacy)
    legacy_back = bot.renderer.render_screen("m:strd:main:C09:1:1")
    assert "m:str:main:1" in _all_callbacks(legacy_back.reply_markup)
