"""Faz 1B + Faz 3 + Faz 4 Telegram UX, hesap düzeltmeleri ve 3 yeni mobil grafik testleri."""
from __future__ import annotations

import ast
import io
import json
import math
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from PIL import Image

from trader_telegram import charts
from trader_telegram.bot import (
    ControlCenterBot,
    MAX_BANNER_FILE_IDS,
    MAX_SEEN_UPDATES,
)
from trader_telegram.charts import (
    _downsample_minmax,
    _extract_strategy_r_series,
    render_cumulative_r_png,
    render_market_contribution_png,
    render_performance_card_png,
    render_strategy_card_png,
    render_strategy_ranking_png,
)
from trader_telegram.config import ControlCenterConfig
from trader_telegram.menus import (
    STRATEGY_LIST_PAGE_SIZE,
    MenuRenderer,
    ReadOnlySnapshot,
    _position_live_metrics,
    _safe_html_text,
)
from trader_telegram.reader import _build_main_strategy_details, _read_virtual_table_summary
from trader_telegram.state import BotStateStore

UTC = timezone.utc
REPO_TRADER = Path(__file__).resolve().parent.parent


class _FakeTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any], Any]] = []
        self._mid = 100

    def __call__(self, url: str, json: Any = None, timeout: Any = None, files: Any = None):
        method = url.rsplit("/", 1)[-1]
        self.calls.append((method, dict(json or {}), files))
        if method in ("sendMessage", "sendPhoto"):
            self._mid += 1
            return 200, {"ok": True, "result": {"message_id": self._mid}}
        if method in ("editMessageText", "editMessageMedia", "deleteMessage", "answerCallbackQuery"):
            return 200, {"ok": True, "result": True}
        return 200, {"ok": True, "result": []}


def _cfg(tmp_path: Path) -> ControlCenterConfig:
    return ControlCenterConfig(
        token="123456:TEST_TOKEN_SECRET",
        chat_id=900111222,
        user_id=900111222,
        data_dir=tmp_path / "data",
        state_dir=tmp_path / "state",
        strategies_path=REPO_TRADER / "config" / "paper_strategies.json",
        universe_path=REPO_TRADER / "config" / "universe.production.json",
    )


def _cb(uid: int, data: str, ts: int, message_id: int = 55) -> dict[str, Any]:
    return {
        "update_id": uid,
        "callback_query": {
            "id": f"cb-{uid}",
            "data": data,
            "from": {"id": 900111222, "is_bot": False},
            "message": {"message_id": message_id, "date": ts, "chat": {"id": 900111222, "type": "private"}},
        },
    }


def _assert_valid_png(png: bytes | None, *, min_w: int = 900) -> Image.Image:
    assert png is not None
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    im = Image.open(io.BytesIO(png))
    assert im.width >= min_w
    assert im.height >= 200
    return im


# ---------------------------------------------------------------------------
# 1) Faz 1B: Breakeven / trailing stop live_r düzeltmesi
# ---------------------------------------------------------------------------
def test_faz1b_position_live_metrics_breakeven_stop_never_explodes():
    # Trailing stop başabaşa çekilmiş (stop == entry_price), ama initial_stop var
    pct, lr = _position_live_metrics(
        {
            "side": "long",
            "entry_price": 100.0,
            "mark": 106.0,
            "stop": 100.0,
            "initial_stop": 97.0,
        }
    )
    assert pct is not None and math.isclose(pct, 6.0, rel_tol=1e-6)
    assert lr is not None and math.isclose(lr, 2.0, rel_tol=1e-6)

    # planned_stop ile short pozisyon
    pct_s, lr_s = _position_live_metrics(
        {
            "side": "short",
            "entry_price": 200.0,
            "mark": 190.0,
            "stop": 200.0,
            "planned_stop": 205.0,
        }
    )
    assert pct_s is not None and math.isclose(pct_s, 5.0, rel_tol=1e-6)
    assert lr_s is not None and math.isclose(lr_s, 2.0, rel_tol=1e-6)

    # status.json unrealized_r varsa doğrudan ona güvenir
    pct_u, lr_u = _position_live_metrics(
        {
            "side": "long",
            "entry_price": 100.0,
            "mark": 105.0,
            "stop": 100.000001,
            "unrealized_r": 1.67,
        }
    )
    assert pct_u is not None and math.isclose(pct_u, 5.0, rel_tol=1e-6)
    assert lr_u == 1.67

    # initial_stop / planned_stop / unrealized_r yok ve stop başabaşta (veya 1e-8 mesafede) -> patlamaz, None döner
    pct_be, lr_be = _position_live_metrics(
        {
            "side": "long",
            "entry_price": 100.0,
            "mark": 105.0,
            "stop": 100.000001,
        }
    )
    assert pct_be is not None and math.isclose(pct_be, 5.0, rel_tol=1e-6)
    assert lr_be is None

    # NaN / inf girdilerde çökmez
    assert _position_live_metrics({"entry_price": float("nan"), "mark": 100.0}) == (None, None)
    assert _position_live_metrics({"entry_price": 100.0, "mark": float("inf")}) == (None, None)


# ---------------------------------------------------------------------------
# 2) Faz 1B: 50+ işlem strateji tam r_series, max_dd_r ve 0 işlemde "Veri yok"
# ---------------------------------------------------------------------------
def test_faz1b_strategy_full_r_series_over_50_trades_and_zero_trade_veri_yok(tmp_path: Path):
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    # 75 kapanan işlem (ilk 25'i +1.0R, sonraki 50'si -0.2R -> toplam +15.0R; son 50 tek başına -10.0R olurdu!)
    closed_chron = []
    for i in range(75):
        rv = 1.0 if i < 25 else -0.2
        closed_chron.append(
            {
                "pair": f"SYM{i}USDT",
                "market": "crypto",
                "strategy_id": "C09",
                "side": "long",
                "timeframe": "4h",
                "exit_ts": now - timedelta(hours=75 - i),
                "exit_reason": "target" if rv > 0 else "stop",
                "r_multiple": rv,
            }
        )
    # _build_main_strategy_details yeniden eskiye sıralı closed_trades alır
    closed_desc = list(reversed(closed_chron))
    details = _build_main_strategy_details(("C09", "C10"), [], closed_desc)

    c09 = details["C09"]
    assert c09["closed"] == 75
    assert len(c09["closed_trades"]) == 50  # Metin detay listesi 50 ile sınırlı
    assert len(c09["r_series"]) == 75       # Grafik tam seri!
    assert math.isclose(sum(c09["r_series"]), 15.0, abs_tol=1e-6)
    assert math.isclose(c09["net_r"], 15.0, abs_tol=1e-2)
    assert c09["max_dd_r"] is not None and math.isclose(c09["max_dd_r"], -10.0, abs_tol=1e-2)

    # _extract_strategy_r_series tam 75 elemanı alır
    extracted = _extract_strategy_r_series(c09)
    assert len(extracted) == 75
    assert math.isclose(sum(extracted), c09["net_r"], abs_tol=1e-2)

    png_c09 = render_strategy_card_png("Paper Strateji", "C09", c09)
    _assert_valid_png(png_c09)

    # 0 işlemde C10: max_dd_r None, r_series boş, metin ve kart "Veri yok"
    c10 = details["C10"]
    assert c10["closed"] == 0
    assert c10["r_series"] == []
    assert c10["max_dd_r"] is None
    png_c10 = render_strategy_card_png("Paper Strateji", "C10", c10)
    _assert_valid_png(png_c10)

    snap = ReadOnlySnapshot(generated_at=now, main_strategies=("C09", "C10"), strategy_details=details)
    renderer = MenuRenderer(_cfg(tmp_path), BotStateStore(_cfg(tmp_path).state_dir), lambda: snap)
    det_v = renderer.render_screen("m:strd:main:C10:1:1")
    assert "Net R: <b>Veri yok</b>" in det_v.text
    assert "0,00 R" not in det_v.text

    # Sanal SQLite tablosu (shadow_trades) için de 60 işlemde tam r_series doğrulaması
    db_path = tmp_path / "shadow_trades.sqlite"
    con = sqlite3.connect(db_path)
    con.execute(
        "CREATE TABLE shadow_trades (short_strategy_id TEXT, status TEXT, net_r REAL, instrument_id TEXT, exit_ts TEXT)"
    )
    for i in range(60):
        rv = 1.5 if i < 10 else -0.1
        con.execute(
            "INSERT INTO shadow_trades VALUES (?, 'closed', ?, ?, ?)",
            ("S03A", rv, f"BINANCE:COIN{i}USDT:SPOT", (now - timedelta(hours=60 - i)).isoformat()),
        )
    con.commit()
    con.close()
    vsum = _read_virtual_table_summary(db_path, "shadow_trades")
    assert vsum is not None
    s03 = vsum["by_strategy"]["S03A"]
    assert s03["closed"] == 60
    assert len(s03["closed_trades"]) == 50
    assert len(s03["r_series"]) == 60
    assert math.isclose(sum(s03["r_series"]), 10.0, abs_tol=1e-6)
    assert s03["max_dd_r"] is not None and math.isclose(s03["max_dd_r"], -5.0, abs_tol=1e-2)


# ---------------------------------------------------------------------------
# 3) Faz 4: Edge-case'ler (0, 1, NaN/inf, 2000+, aşırı R, uzun Türkçe, _HAS_PIL=False)
# ---------------------------------------------------------------------------
def test_faz4_charts_edge_cases_downsample_turkish_and_fail_closed(monkeypatch):
    # 0 işlem
    _assert_valid_png(render_performance_card_png(period_label="Günlük", perf_data={"n": 0}, r_values=[]))
    # 1 işlem
    _assert_valid_png(render_performance_card_png(period_label="Günlük", perf_data={"n": 1, "total_r": 1.25}, r_values=[1.25]))
    # NaN / inf / -inf karışık seri çökmez
    dirty = [1.0, float("nan"), -0.5, float("inf"), float("-inf"), 2.0]
    _assert_valid_png(render_performance_card_png(period_label="Tüm dönem", perf_data=None, r_values=dirty))
    # Aşırı R değerleri
    _assert_valid_png(
        render_performance_card_png(
            period_label="Tüm dönem",
            perf_data={"n": 3, "total_r": 15000.0},
            r_values=[10000.0, -5000.0, 10000.0],
        )
    )

    # 2500 işlem: min/max zarfını koruyan downsampling (<= 300 nokta, global min & max korunur)
    big = [(-1.0 if i % 2 else 1.1) for i in range(2500)]
    big[777] = 120.0
    big[1555] = -95.0
    ds = _downsample_minmax(big, max_points=300)
    assert len(ds) <= 300
    assert ds[0] == (0, big[0])
    assert ds[-1] == (len(big) - 1, big[-1])
    ds_vals = [v for _, v in ds]
    assert max(ds_vals) == 120.0
    assert min(ds_vals) == -95.0
    _assert_valid_png(render_performance_card_png(period_label="Tüm dönem", perf_data=None, r_values=big))

    # Uzun Türkçe etiketlerle taşma olmadan render
    long_tr = "Çok Uzun Türkçe Strateji Başlığı ĞŞİÖÜÇ — Kırılım ve Geri Çekilme Doğrulama v99"
    _assert_valid_png(
        render_strategy_card_png(
            "Paper Stratejisi (Çok Uzun Katman Adı ĞŞİÖÜÇ)",
            long_tr,
            {"open": 1, "closed": 12, "net_r": 4.5, "avg_r": 0.375, "max_dd_r": -1.2, "r_series": [0.5, -0.2, 1.2, 3.0]},
        )
    )

    # _HAS_PIL=False -> tüm grafikler fail-closed None (stdlib PNG yok!)
    monkeypatch.setattr(charts, "_HAS_PIL", False)
    assert render_performance_card_png(period_label="Tümü", perf_data=None, r_values=[1.0, 2.0]) is None
    assert render_strategy_card_png("Paper", "C09", {"closed": 2, "net_r": 3.0, "r_series": [1.0, 2.0]}) is None
    assert render_strategy_ranking_png({"C09": {"closed": 5, "net_r": 2.0}}) is None
    assert render_market_contribution_png({"crypto": {"n": 3, "total_r": 1.5}}) is None
    assert render_cumulative_r_png([1.0, 2.0, -0.5]) is None

    # TTF font bulunamadığında da fail-closed None
    monkeypatch.setattr(charts, "_HAS_PIL", True)
    monkeypatch.setattr(charts, "_FONT_CACHE", {})
    monkeypatch.setattr(charts, "_find_ttf_path", lambda kind: None)
    assert render_performance_card_png(period_label="Tümü", perf_data=None, r_values=[1.0, 2.0]) is None
    assert render_strategy_ranking_png({"C09": {"closed": 5, "net_r": 2.0}}) is None
    assert render_market_contribution_png({"crypto": {"n": 3, "total_r": 1.5}}) is None


# ---------------------------------------------------------------------------
# 4) Faz 4: Grafik 2 (Eleme Panosu) ve Grafik 3 (4 Piyasa Katkı)
# ---------------------------------------------------------------------------
def test_faz4_ranking_chart_and_market_contribution_chart():
    # 32 strateji: bazıları n < 30 (erken örnek), bazıları n >= 30, bazıları 0 işlem
    strat_details: dict[str, dict[str, Any]] = {}
    display_names: dict[str, str] = {}
    for i in range(1, 33):
        sid = f"C{i:02d}"
        display_names[sid] = f"Strateji-ĞŞİ-{i:02d}"
        if i > 28:
            strat_details[sid] = {"closed": 0, "open": 0, "net_r": 0.0, "max_dd_r": None, "r_series": []}
        else:
            n = 12 if i % 3 == 0 else 42
            net_r = round(18.0 - i * 1.1, 2)
            strat_details[sid] = {"closed": n, "open": 1, "net_r": net_r, "max_dd_r": -2.4, "r_series": []}

    png_rank = render_strategy_ranking_png(strat_details, display_names=display_names)
    _assert_valid_png(png_rank)

    # Kapanan işlemli strateji yoksa None
    assert render_strategy_ranking_png({"C01": {"closed": 0, "net_r": 0.0}}) is None

    # 4 Piyasa Katkı Grafiği (yapısal market_details, sıfır regex)
    by_market = {
        "crypto": {"n": 24, "total_r": 8.45},
        "us": {"n": 11, "total_r": -2.10},
        "bist": {"n": 6, "total_r": 3.20},
        "commodity": {"n": 0, "total_r": 0.0},
    }
    market_details = {
        "crypto": {"target_count": 29, "fresh_count": 29, "freshness_verified": True, "status": "ok", "is_outdated_copy": False},
        "us": {"target_count": 30, "fresh_count": 24, "freshness_verified": True, "status": "ok", "is_outdated_copy": False},
        "bist": {"target_count": 30, "fresh_count": 0, "freshness_verified": True, "status": "stale_or_delayed", "is_outdated_copy": True},
        "commodity": {"target_count": 9, "fresh_count": None, "freshness_verified": False, "status": "unverified", "is_outdated_copy": False},
    }
    png_mkt = render_market_contribution_png(by_market, market_details, period_label="Aylık")
    _assert_valid_png(png_mkt)


# ---------------------------------------------------------------------------
# 5) Faz 3: Düz HTML, güvenli HTML kısaltma, inline piyasa filtresi, a:delmsg,
#           _seen_updates & _banner_file_ids üst sınırları, trader_engine yasağı
# ---------------------------------------------------------------------------
def test_faz3_plain_html_inline_filter_delmsg_bounded_caches_and_no_engine_import(tmp_path: Path):
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    ts = int(now.timestamp())
    cfg = _cfg(tmp_path)

    # Güvenli HTML kısaltma: açık etiketler bozulmadan kapanır
    long_html = "<b>Başlık</b>\n<blockquote>" + ("Uzun satır <code>kod</code> " * 250) + "</blockquote>"
    short = _safe_html_text(long_html, limit=300)
    assert len(short) <= 300
    assert short.endswith("</blockquote>")
    assert short.count("<blockquote>") == short.count("</blockquote>")

    # 8'li sayfa boyutu, n / Ort. R / Max DD metinde, inline piyasa filtresi üstte
    assert STRATEGY_LIST_PAGE_SIZE == 8
    snap = ReadOnlySnapshot(
        generated_at=now,
        last_scan_at=now,
        main_strategies=tuple(f"C{i:02d}" for i in range(1, 17)),
        shadow_strategies=(),
        hidden_strategies=(),
        strategy_details={
            "C01": {"open": 1, "closed": 35, "net_r": 6.4, "avg_r": 0.18, "max_dd_r": -1.9, "r_series": [1.0] * 35},
            "C02": {"open": 0, "closed": 10, "net_r": -2.1, "avg_r": -0.21, "max_dd_r": -2.5, "r_series": [-0.21] * 10},
        },
        performance_by_period={
            "all": {
                "n": 45,
                "total_r": 4.3,
                "avg_r": 0.095,
                "max_dd_r": -2.5,
                "by_market": {"crypto": {"n": 45, "total_r": 4.3}},
            }
        },
    )
    tr = _FakeTransport()
    bot = ControlCenterBot(cfg, http_post=tr, now_fn=lambda: now, snapshot_fn=lambda: snap)

    # Standart ekranlar düz HTML (media_bytes is None)
    for route in ("m:home", "m:more", "m:sig:all:1", "m:pf:all:1", "m:perf:all", "m:mkt", "m:str", "m:ai", "m:sys"):
        v = bot.renderer.render_screen(route)
        assert v.media_bytes is None, f"Düz HTML olmalıydı: {route}"

    # m:more sadeleşmesi
    more_cbs = {b["callback_data"] for row in bot.renderer.render_screen("m:more").reply_markup["inline_keyboard"] for b in row}
    assert "m:str" in more_cbs
    assert "m:perf:all" not in more_cbs
    assert "m:notif" not in more_cbs

    # Sinyaller ve Portföy üst satırda tek satır inline piyasa filtresi
    for src in ("sig", "pf"):
        v = bot.renderer.render_screen(f"m:{src}:all:1")
        first_row = v.reply_markup["inline_keyboard"][0]
        assert [b["callback_data"] for b in first_row] == [
            f"m:{src}:all:1",
            f"m:{src}:crypto:1",
            f"m:{src}:us:1",
            f"m:{src}:bist:1",
            f"m:{src}:commodity:1",
        ]

    # Strateji listesi: n, Ort. R, Max DD ve Eleme Panosu (a:chart:rank) butonu
    str_v = bot.renderer.render_screen("m:str")
    assert "n=35" in str_v.text and "Ort. R" in str_v.text and "Max DD" in str_v.text
    str_cbs = {b["callback_data"] for row in str_v.reply_markup["inline_keyboard"] for b in row}
    assert "a:chart:rank" in str_cbs

    # Grafik callback'leri + ✕ Kapat (a:delmsg) butonu
    bot.process_updates([_cb(1, "a:chart:rank", ts)])
    bot.process_updates([_cb(2, "a:chart:mktcontrib", ts)])
    bot.process_updates([_cb(3, "a:chart:ml1", ts)])
    photos = [c for c in tr.calls if c[0] == "sendPhoto"]
    assert len(photos) == 2
    for _, payload, _ in photos:
        kb_cbs = {b["callback_data"] for row in payload["reply_markup"]["inline_keyboard"] for b in row}
        assert "a:delmsg" in kb_cbs
    # Eski a:chart:ml1 temiz metin döndü ve ✕ Kapat içerir
    msgs = [c for c in tr.calls if c[0] == "sendMessage"]
    assert len(msgs) == 1
    msg_cbs = {b["callback_data"] for row in msgs[0][1]["reply_markup"]["inline_keyboard"] for b in row}
    assert "a:delmsg" in msg_cbs

    # a:delmsg -> deleteMessage çağırır
    bot.process_updates([_cb(4, "a:delmsg", ts, message_id=101)])
    del_calls = [c for c in tr.calls if c[0] == "deleteMessage"]
    assert len(del_calls) == 1
    assert del_calls[0][1] == {"chat_id": cfg.chat_id, "message_id": 101}

    # _seen_updates üst sınırı (MAX_SEEN_UPDATES)
    for uid in range(1000, 1000 + MAX_SEEN_UPDATES + 250):
        bot._remember_update(uid)
    assert len(bot._seen_updates) == MAX_SEEN_UPDATES
    assert 1000 not in bot._seen_updates
    assert (1000 + MAX_SEEN_UPDATES + 249) in bot._seen_updates

    # _banner_file_ids üst sınırı (MAX_BANNER_FILE_IDS)
    for i in range(MAX_BANNER_FILE_IDS + 40):
        bot._cache_photo_file_id(f"k:{i}", {"photo": [{"file_id": f"fid_{i}"}]})
    assert len(bot._banner_file_ids) == MAX_BANNER_FILE_IDS
    assert "k:0" not in bot._banner_file_ids
    assert f"k:{MAX_BANNER_FILE_IDS + 39}" in bot._banner_file_ids

    # Kırmızı çizgi: trader_telegram hiçbir dosyasında trader_engine import etmez
    tg_dir = REPO_TRADER / "src" / "trader_telegram"
    for py_file in sorted(tg_dir.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("trader_engine"), f"Yasak import: {py_file.name}"
            elif isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("trader_engine"), f"Yasak import: {py_file.name}"
