"""Telegram Performans kartı ve Kümülatif R grafiği mobil okunaklılık ve kapsam testleri."""
from __future__ import annotations

import io
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from PIL import Image

from trader_telegram.bot import ControlCenterBot
from trader_telegram.charts import (
    build_performance_card_metadata,
    render_cumulative_r_png,
    render_performance_card_png,
)
from trader_telegram.config import ControlCenterConfig
from trader_telegram.menus import MenuRenderer, ReadOnlySnapshot
from trader_telegram.reader import _compute_period_perf
from trader_telegram.state import BotStateStore

UTC = timezone.utc


class _FakePhotoTransport:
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
    data_dir = tmp_path / "data_ro"
    state_dir = tmp_path / "bot_state"
    data_dir.mkdir(parents=True, exist_ok=True)
    state_dir.mkdir(parents=True, exist_ok=True)
    return ControlCenterConfig(
        token="123456:TESTTOKEN",
        chat_id=900111222,
        user_id=900111222,
        data_dir=data_dir,
        state_dir=state_dir,
        strategies_path=tmp_path / "paper_strategies.json",
        universe_path=tmp_path / "universe.json",
    )


def _assert_valid_dark_png_and_360_preview(png: bytes | None) -> tuple[int, int]:
    assert png is not None
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    img = Image.open(io.BytesIO(png)).convert("RGB")
    w, h = img.size
    assert w == 960
    assert h >= 420
    # Koyu tema doğrulaması: ortalama parlaklık koyu olmalı (< 80 / 255)
    sample = img.resize((48, 32), Image.Resampling.BILINEAR)
    pixels = list(sample.getdata())
    avg_luma = sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in pixels) / len(pixels)
    assert avg_luma < 80.0
    # 360px önizleme sorunsuz üretilebilmeli
    preview_h = int(round(h * (360 / w)))
    preview = img.resize((360, preview_h), Image.Resampling.LANCZOS)
    assert preview.size == (360, preview_h)
    return w, h


def test_performance_card_empty_single_negative_and_positive_cases():
    # 1) Veri olmayan durum
    meta_empty = build_performance_card_metadata(
        period_label="Son 24 saat",
        perf_data={"n": 0, "total_r": None, "win_rate": None},
        r_values=[],
    )
    assert meta_empty["hero_text"] == "Veri yok"
    assert meta_empty["trade_count_text"] == "0 işlem"
    assert meta_empty["date_range_text"] == "Tarih aralığı yok"
    assert meta_empty["last_value_text"] is None
    assert meta_empty["strategy_count"] is None
    assert "10 Ana Strateji" not in meta_empty["scope_text"]
    assert "Parasal getiri değil" in meta_empty["unit_note"]
    for sym in ("$", "USD", "TRY", "₺"):
        assert sym not in meta_empty["hero_text"]

    png_empty = render_performance_card_png(
        period_label="Son 24 saat",
        perf_data={"n": 0, "total_r": None, "win_rate": None},
        r_values=[],
    )
    _assert_valid_dark_png_and_360_preview(png_empty)
    assert render_cumulative_r_png([]) is None

    # 2) Tek işlemli durum (pozitif ve negatif)
    meta_one_pos = build_performance_card_metadata(
        period_label="Son 7 gün",
        perf_data={
            "n": 1,
            "total_r": 1.4,
            "win_rate": 100.0,
            "date_start": "2026-12-17T14:00:00+00:00",
            "date_end": "2026-12-17T14:00:00+00:00",
            "strategy_count": 1,
        },
        r_values=[1.4],
    )
    assert meta_one_pos["hero_text"] == "+1,40 R"
    assert meta_one_pos["last_value_text"] == "Son: +1,40 R"
    assert meta_one_pos["scope_text"] == "Son 7 gün · 1 işlem · 1 strateji"
    assert meta_one_pos["date_range_text"] == "17.12.2026"
    png_one_pos = render_performance_card_png(
        period_label="Son 7 gün",
        perf_data={"n": 1, "total_r": 1.4, "win_rate": 100.0, "date_start": "2026-12-17T14:00:00+00:00", "date_end": "2026-12-17T14:00:00+00:00", "strategy_count": 1},
        r_values=[1.4],
    )
    _assert_valid_dark_png_and_360_preview(png_one_pos)
    assert render_cumulative_r_png([1.4]) is None

    png_one_neg = render_performance_card_png(
        period_label="Son 7 gün",
        perf_data={"n": 1, "total_r": -1.0, "win_rate": 0.0, "date_start": "2026-12-17T14:00:00+00:00", "date_end": "2026-12-17T14:00:00+00:00", "strategy_count": 1},
        r_values=[-1.0],
    )
    _assert_valid_dark_png_and_360_preview(png_one_neg)

    # 3) Negatif çoklu işlem
    neg_vals = [-1.0, 0.5, -1.2, -0.8, 0.3]
    meta_neg = build_performance_card_metadata(
        period_label="Son 30 gün",
        perf_data={
            "n": 5,
            "total_r": -2.2,
            "win_rate": 40.0,
            "date_start": "2026-11-20T09:00:00+00:00",
            "date_end": "2026-12-17T18:00:00+00:00",
            "strategy_count": 2,
        },
        r_values=neg_vals,
    )
    assert meta_neg["hero_text"] == "−2,20 R"
    assert meta_neg["last_value_text"] == "Son: −2,20 R"
    assert meta_neg["scope_text"] == "Son 30 gün · 5 işlem · 2 strateji"
    assert meta_neg["date_range_text"] == "20.11.2026 – 17.12.2026"
    png_neg = render_cumulative_r_png(
        neg_vals,
        subtitle="Son 30 gün",
        stats={"n": 5, "total_r": -2.2, "win_rate": 40.0, "strategy_count": 2},
        date_range="20.11.2026 – 17.12.2026",
    )
    _assert_valid_dark_png_and_360_preview(png_neg)

    # 4) Pozitif çoklu işlem
    pos_vals = [1.2, -0.8, 1.5, 0.9, -0.5, 1.8]
    meta_pos = build_performance_card_metadata(
        period_label="Tüm dönem",
        perf_data={
            "n": 6,
            "total_r": 4.1,
            "win_rate": 66.7,
            "date_start": "2026-11-01T08:00:00+00:00",
            "date_end": "2026-12-17T19:00:00+00:00",
            "strategy_count": 3,
        },
        r_values=pos_vals,
    )
    assert meta_pos["hero_text"] == "+4,10 R"
    assert meta_pos["last_value_text"] == "Son: +4,10 R"
    assert meta_pos["scope_text"] == "Tüm dönem · 6 işlem · 3 strateji"
    assert meta_pos["date_range_text"] == "01.11.2026 – 17.12.2026"
    png_pos = render_performance_card_png(
        period_label="Tüm dönem",
        perf_data={
            "n": 6,
            "total_r": 4.1,
            "win_rate": 66.7,
            "date_start": "2026-11-01T08:00:00+00:00",
            "date_end": "2026-12-17T19:00:00+00:00",
            "strategy_count": 3,
        },
        r_values=pos_vals,
    )
    _assert_valid_dark_png_and_360_preview(png_pos)


def test_history_truncation_notice_and_scope_matching():
    # Açık geçmiş sınırı bayrağı + toplam kayıt sayısı
    meta_trunc = build_performance_card_metadata(
        period_label="Tüm dönem",
        perf_data={"n": 10000, "total_r": 12.4, "win_rate": 54.0, "strategy_count": 4},
        r_values=[1.0, -0.5, 1.2],
        history_truncated=True,
        history_limit=10000,
        total_available=12450,
    )
    assert meta_trunc["history_truncated"] is True
    assert meta_trunc["truncation_text"] is not None
    assert "Geçmiş sınırı" in meta_trunc["truncation_text"]
    assert "12.450" in meta_trunc["truncation_text"]

    # Yalnızca limit bilindiğinde de uyarı görünmeli
    meta_lim = build_performance_card_metadata(
        period_label="Tüm dönem",
        perf_data={"n": 50, "total_r": 3.0, "win_rate": 60.0},
        r_values=[1.0, 2.0],
        history_truncated=True,
        history_limit=50,
    )
    assert meta_lim["history_truncated"] is True
    assert "Geçmiş sınırı" in (meta_lim["truncation_text"] or "")

    # Truncated kart normal karttan daha uzun olmalı (uyarı bandı çizildiği için)
    png_normal = render_performance_card_png(
        period_label="Tüm dönem",
        perf_data={"n": 3, "total_r": 1.7, "win_rate": 66.7},
        r_values=[1.0, -0.5, 1.2],
    )
    png_trunc = render_performance_card_png(
        period_label="Tüm dönem",
        perf_data={"n": 3, "total_r": 1.7, "win_rate": 66.7},
        r_values=[1.0, -0.5, 1.2],
        history_truncated=True,
        history_limit=10000,
        total_available=12450,
    )
    _, h_norm = _assert_valid_dark_png_and_360_preview(png_normal)
    _, h_trunc = _assert_valid_dark_png_and_360_preview(png_trunc)
    assert h_trunc > h_norm


def test_reader_period_perf_and_bot_chart_callback_remove_hardcoded_10_strategies(tmp_path: Path):
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    closed = [
        {"strategy_id": "C09", "market": "crypto", "r_multiple": 1.5, "exit_ts": now - timedelta(days=10)},
        {"strategy_id": "C14", "market": "us", "r_multiple": -1.0, "exit_ts": now - timedelta(days=3)},
        {"strategy_id": "C09", "market": "crypto", "r_multiple": 2.0, "exit_ts": now - timedelta(hours=2)},
    ]
    perf_all = _compute_period_perf(
        closed,
        [],
        None,
        history_truncated=True,
        history_limit=10000,
        total_available=11200,
    )
    assert perf_all["strategy_count"] == 2
    assert perf_all["strategy_ids"] == ["C09", "C14"]
    assert perf_all["date_start"] is not None
    assert perf_all["date_end"] is not None
    assert perf_all["history_truncated"] is True
    assert perf_all["history_limit"] == 10000
    assert perf_all["total_available"] == 11200

    # MenuRenderer ve Bot üzerinden a:chart:perf akışı: sabit "10 Ana Strateji" olmamalı
    snap = ReadOnlySnapshot(
        generated_at=now,
        closed_trades=tuple(
            {
                "strategy_id": c["strategy_id"],
                "market": c["market"],
                "r_multiple": c["r_multiple"],
                "exit_ts": c["exit_ts"].isoformat(),
            }
            for c in reversed(closed)
        ),
        closed_trades_truncated=True,
        closed_trades_limit=10000,
        closed_trades_total=11200,
        performance_by_period={"all": perf_all},
    )
    cfg = _cfg(tmp_path)
    state = BotStateStore(cfg.state_dir)
    renderer = MenuRenderer(cfg, state, snapshot_fn=lambda: snap)
    view = renderer.render_screen("m:perf:all")
    assert view.media_bytes and view.media_bytes.startswith(b"\x89PNG")
    assert "10 Ana Strateji" not in view.text
    assert "Net R:" not in view.text
    assert view.fallback_text and "Net R:" in view.fallback_text

    tr = _FakePhotoTransport()
    bot = ControlCenterBot(cfg, http_post=tr, now_fn=lambda: now, snapshot_fn=lambda: snap)
    ts = int(now.timestamp())
    bot.process_updates(
        [
            {
                "update_id": 1,
                "callback_query": {
                    "id": "cb-perf",
                    "data": "a:chart:perf",
                    "from": {"id": cfg.user_id, "is_bot": False},
                    "message": {
                        "message_id": 10,
                        "date": ts,
                        "chat": {"id": cfg.chat_id, "type": "private"},
                    },
                },
            }
        ]
    )
    photo_calls = [c for c in tr.calls if c[0] == "sendPhoto"]
    assert len(photo_calls) == 1
    _, payload, files = photo_calls[0]
    assert "10 Ana Strateji" not in payload["caption"]
    assert "2 strateji" in payload["caption"]
    assert "Risk birimi" in payload["caption"]
    _assert_valid_dark_png_and_360_preview(files["photo"][1])
