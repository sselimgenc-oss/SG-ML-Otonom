"""T04 (A10) — Neon V1 ust zaman dilimi (4h HTF) `_htf_direction` hizalama ve nedensellik sozlesmesi.

Deterministik 4h EMA50 yon degisimi (20:00 DOWN -> 00:00 UP -> 04:00 DOWN -> 08:00 UP)
uzerinde UTC 03:00..09:00 karar anlari icin hem `up` hem `dn` yonlerini 6 kontrol ile sinar:
1. Tam gecmis,
2. D'de kesilmis gecmis (yalniz kapanmis 4h barlar),
3. D sonrasi verilerin mutasyonu (gercek lookahead kontrolu),
4. Kapanmamis 4h barin D=05:00 kararina etkisi,
5. Tam 4h kapanis sinirlari (D=04:00, D=08:00),
6. WindowedSignalSource vs PrecomputedSignalSource esit isinma (gercek bar sayilariyla) paritesi.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from trader_engine.marketdata.sources import StoreSource
from trader_engine.precomputed import PrecomputedSignalSource
from trader_engine.strategies.neon_v1 import NeonV1Strateji, _htf_direction
from trader_engine.strategy_runner import WindowedSignalSource

from neon_test_support import default_signal_params_dict, populate_market_store

DAY = datetime(2026, 3, 11, 0, 0, tzinfo=timezone.utc)
DECISION_TIMES: tuple[datetime, ...] = tuple(DAY + timedelta(hours=h) for h in range(3, 10))

# Her karar ani D icin beklenen (htf_up, htf_dn) degerleri (son kapanmis 4h bar)
EXPECTED_DIR_BY_D: dict[datetime, tuple[bool, bool]] = {
    DAY + timedelta(hours=3): (False, True),  # son kapali 4h: 20:00..00:00 (DOWN)
    DAY + timedelta(hours=4): (True, False),  # son kapali 4h: 00:00..04:00 (UP)
    DAY + timedelta(hours=5): (True, False),  # son kapali 4h: 00:00..04:00 (UP)
    DAY + timedelta(hours=6): (True, False),  # son kapali 4h: 00:00..04:00 (UP)
    DAY + timedelta(hours=7): (True, False),  # son kapali 4h: 00:00..04:00 (UP)
    DAY + timedelta(hours=8): (False, True),  # son kapali 4h: 04:00..08:00 (DOWN)
    DAY + timedelta(hours=9): (False, True),  # son kapali 4h: 04:00..08:00 (DOWN)
}


def _make_htf_flip_series(n_warmup_1h: int = 1280) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Esit ve yeterli isinma ile 4h EMA50 yonunu 00:00->UP, 04:00->DOWN, 08:00->UP ceviren 1h ve 4h serileri."""
    end_dt = DAY + timedelta(hours=12)
    total_1h = n_warmup_1h + 12
    start_open = end_dt - timedelta(hours=total_1h)
    idx_1h = pd.date_range(start=start_open, periods=total_1h, freq="1h", tz=timezone.utc)

    closes = np.linspace(12000.0, 10000.0, total_1h)

    mask_00 = (idx_1h >= pd.Timestamp(DAY)) & (idx_1h < pd.Timestamp(DAY + timedelta(hours=4)))
    closes[mask_00] = 13500.0

    mask_04 = (idx_1h >= pd.Timestamp(DAY + timedelta(hours=4))) & (idx_1h < pd.Timestamp(DAY + timedelta(hours=8)))
    closes[mask_04] = 7500.0

    mask_08 = (idx_1h >= pd.Timestamp(DAY + timedelta(hours=8))) & (idx_1h < pd.Timestamp(DAY + timedelta(hours=12)))
    closes[mask_08] = 14000.0

    opens = closes - 5.0
    highs = np.maximum(opens, closes) + 15.0
    lows = np.minimum(opens, closes) - 15.0
    vols = np.full(total_1h, 100.0)
    df_1h = pd.DataFrame(
        {"open": opens, "high": highs, "low": lows, "close": closes, "volume": vols},
        index=idx_1h,
    )
    counts = df_1h["close"].resample("4h", label="left", closed="left").count()
    df_4h = df_1h.resample("4h", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    )
    df_4h = df_4h.loc[counts == 4].dropna()

    c4 = df_4h["close"]
    ema50 = c4.ewm(span=50, adjust=False).mean()
    assert bool((c4 > ema50).loc[pd.Timestamp(DAY - timedelta(hours=4))]) is False
    assert bool((c4 < ema50).loc[pd.Timestamp(DAY - timedelta(hours=4))]) is True
    assert bool((c4 > ema50).loc[pd.Timestamp(DAY)]) is True
    assert bool((c4 < ema50).loc[pd.Timestamp(DAY)]) is False
    assert bool((c4 > ema50).loc[pd.Timestamp(DAY + timedelta(hours=4))]) is False
    assert bool((c4 < ema50).loc[pd.Timestamp(DAY + timedelta(hours=4))]) is True
    assert bool((c4 > ema50).loc[pd.Timestamp(DAY + timedelta(hours=8))]) is True
    assert bool((c4 < ema50).loc[pd.Timestamp(DAY + timedelta(hours=8))]) is False
    return df_1h, df_4h


def _eval_htf_at_D(df_4h: pd.DataFrame, df_1h: pd.DataFrame, D: datetime) -> tuple[bool, bool]:
    """Karar ani D'de (son kapali 1h bar open_ts = D - 1h) `_htf_direction` (up, dn) sonucunu dondurur."""
    up, dn = _htf_direction(df_4h, df_1h.index)
    bar_open = pd.Timestamp(D - timedelta(hours=1))
    return bool(up.loc[bar_open]), bool(dn.loc[bar_open])


def test_check1_full_history_htf_alignment_03_to_09():
    """Kontrol 1 (Tam gecmis): 03:00..09:00 karar anlarinda `_htf_direction` hem up hem dn yonunde son kapali 4h bari yansitmali."""
    df_1h, df_4h = _make_htf_flip_series()
    mismatches = {}
    for D in DECISION_TIMES:
        got = _eval_htf_at_D(df_4h, df_1h, D)
        exp = EXPECTED_DIR_BY_D[D]
        if got != exp:
            mismatches[D.strftime("%H:%M")] = {"expected_up_dn": exp, "got_up_dn": got}
    assert not mismatches, f"Tam gecmiste 4h `_htf_direction` uyusmazligi (asiri eski veri / sinir kaymasi): {mismatches}"


def test_check2_truncated_history_at_D_matches_causal_truth():
    """Kontrol 2 (D'de kesilmis gecmis): Yalniz kapanmis 4h barlar verildiginde up ve dn yonleri son kapali 4h barla uyusmali."""
    df_1h, df_4h = _make_htf_flip_series()
    mismatches = {}
    for D in DECISION_TIMES:
        sub_1h = df_1h.loc[df_1h.index <= pd.Timestamp(D - timedelta(hours=1))]
        sub_4h = df_4h.loc[df_4h.index <= pd.Timestamp(D - timedelta(hours=4))]
        got = _eval_htf_at_D(sub_4h, sub_1h, D)
        exp = EXPECTED_DIR_BY_D[D]
        if got != exp:
            mismatches[D.strftime("%H:%M")] = {"expected_up_dn": exp, "got_up_dn": got}
    assert not mismatches, f"D'de kesilmis gecmiste 4h `_htf_direction` uyusmazligi: {mismatches}"


def test_check3_mutating_data_after_D_causes_zero_change_at_D():
    """Kontrol 3 (D sonrasi mutasyon — gercek lookahead kontrolu): D sonrasi 4h verisi degisse de D sonucu (up, dn) degismemeli."""
    df_1h, df_4h = _make_htf_flip_series()
    for D in DECISION_TIMES:
        base_val = _eval_htf_at_D(df_4h, df_1h, D)
        mut_4h = df_4h.copy()
        future_mask = mut_4h.index > pd.Timestamp(D - timedelta(hours=4))
        mut_4h.loc[future_mask, "close"] = 99999.0
        mut_val = _eval_htf_at_D(mut_4h, df_1h, D)
        assert mut_val == base_val, f"Gercek lookahead tespit edildi @ {D.isoformat()}: base={base_val}, mutated={mut_val}"


def test_check4_incomplete_4h_bar_does_not_leak_into_D():
    """Kontrol 4 (Kapanmamis 4h bar): D=05:00'te acik olan 04:00..08:00 barinin eklenmesi D=05:00 (up, dn) sonucunu degistirmemeli."""
    df_1h, df_4h = _make_htf_flip_series()
    D = DAY + timedelta(hours=5)
    sub_1h = df_1h.loc[df_1h.index <= pd.Timestamp(D - timedelta(hours=1))]
    closed_4h = df_4h.loc[df_4h.index <= pd.Timestamp(D - timedelta(hours=4))]
    with_incomplete = df_4h.loc[df_4h.index <= pd.Timestamp(DAY + timedelta(hours=4))]

    val_closed = _eval_htf_at_D(closed_4h, sub_1h, D)
    val_with_inc = _eval_htf_at_D(with_incomplete, sub_1h, D)
    assert val_closed == val_with_inc, (
        f"Kapanmamis 4h bar (04:00..08:00) D=05:00 kararini etkiledi: "
        f"yalniz_kapali={val_closed}, kapanmamis_dahil={val_with_inc}"
    )


@pytest.mark.parametrize("boundary_hour", [4, 8])
def test_check5_exact_4h_close_boundary(boundary_hour):
    """Kontrol 5 (Tam 4h kapanis siniri): D=04:00 ve D=08:00 aninda tam o anda kapanan 4h bar hem up hem dn yonunde etkin olmali."""
    df_1h, df_4h = _make_htf_flip_series()
    D = DAY + timedelta(hours=boundary_hour)
    sub_1h = df_1h.loc[df_1h.index <= pd.Timestamp(D - timedelta(hours=1))]
    sub_4h = df_4h.loc[df_4h.index <= pd.Timestamp(D - timedelta(hours=4))]

    got = _eval_htf_at_D(sub_4h, sub_1h, D)
    exp = EXPECTED_DIR_BY_D[D]
    assert got == exp, (
        f"Tam 4h kapanis sinirinda (D={D.strftime('%H:%M')} UTC) yeni kapanan 4h bar yansimadi: "
        f"expected_up_dn={exp}, got_up_dn={got}"
    )


def test_check6_windowed_vs_precomputed_signal_source_htf_parity(tmp_path):
    """Kontrol 6 (Yol tutarliligi): Esit isinma bar sayilariyla WindowedSignalSource ve PrecomputedSignalSource ayni sonucu uretmeli."""
    # WindowedSignalSource 1h penceresi 1300 bar (veya mevcut toplam) alir; Precomputed ayni depodan tam gecmisi yukler.
    # Toplam 1h bar sayisi <= 1290 secilerek iki kaynagin da D=05:00 itibariyle ayni baslangic tarihinden itibaren
    # esit isinma gecmisiyle (1h ve 4h bar sayilari kanitlanarak) calismasi garanti edilir.
    df_1h, _ = _make_htf_flip_series(n_warmup_1h=1200)

    t_04 = pd.Timestamp(DAY + timedelta(hours=4))
    pos = df_1h.index.get_loc(t_04)
    assert isinstance(pos, int)
    df_1h.iloc[pos - 2, df_1h.columns.get_loc("high")] = 13560.0
    df_1h.iloc[pos - 1, df_1h.columns.get_loc("high")] = 13520.0
    df_1h.iloc[pos - 1, df_1h.columns.get_loc("close")] = 13510.0
    df_1h.iloc[pos, df_1h.columns.get_loc("open")] = 13510.0
    df_1h.iloc[pos, df_1h.columns.get_loc("high")] = 13550.0
    df_1h.iloc[pos, df_1h.columns.get_loc("low")] = 13505.0
    df_1h.iloc[pos, df_1h.columns.get_loc("close")] = 13540.0

    db_path = tmp_path / "htf_parity.sqlite"
    populate_market_store(
        db_path,
        ("BTC/USDT",),
        {"BTC/USDT": df_1h},
        active_start=DAY,
        active_end=DAY + timedelta(hours=10),
        now=DAY + timedelta(hours=10),
    )

    view = StoreSource(db_path)
    try:
        # Gercek kullanilan isinma bar sayilarini kaydet
        win_bar_counts: dict[str, tuple[int, int]] = {}
        pre_bar_counts: list[tuple[int, int]] = []

        class _CountingNeon(NeonV1Strateji):
            def __init__(self, sink):
                super().__init__()
                self._sink = sink

            def compute(self, ctx):
                b1 = ctx.bars[ctx.tf]
                b4 = ctx.bars["4h"]
                self._sink.append((len(b1), len(b4), b1.index[0], b4.index[0]))
                return super().compute(ctx)

        win_calls: list[tuple] = []
        strat_win = _CountingNeon(win_calls)
        strat_pre = _CountingNeon(pre_bar_counts)
        params = default_signal_params_dict()
        params["trigger_tf"] = "1h"

        win_src = WindowedSignalSource(view, strat_win)
        pre_src = PrecomputedSignalSource(
            view,
            strat_pre,
            pairs=("BTC/USDT",),
            tf="1h",
            params=params,
            version_id=1,
            end=DAY + timedelta(hours=10),
        )
        assert len(pre_bar_counts) == 1
        pre_n1h, pre_n4h, pre_start_1h, pre_start_4h = pre_bar_counts[0]

        divergences = {}
        for D in DECISION_TIMES:
            win_calls.clear()
            wf = win_src.frame("BTC/USDT", D, params, version_id=1)
            pf = pre_src.frame("BTC/USDT", D, params, version_id=1)
            assert wf.status == "ok" and pf.status == "ok", f"D={D}: win={wf.status}/{wf.detail}, pre={pf.status}/{pf.detail}"
            assert len(win_calls) == 1
            w_n1h, w_n4h, w_start_1h, w_start_4h = win_calls[0]
            win_bar_counts[D.strftime("%H:%M")] = (w_n1h, w_n4h)
            # Esit isinma kaniti: iki yol da ayni ilk 1h ve ilk 4h barindan baslar
            assert w_start_1h == pre_start_1h, f"1h isinma baslangici farkli: win={w_start_1h} vs pre={pre_start_1h}"
            assert w_start_4h == pre_start_4h, f"4h isinma baslangici farkli: win={w_start_4h} vs pre={pre_start_4h}"

            w_sig = (wf.last.signal, wf.last.setup, wf.last.side)
            p_sig = (pf.last.signal, pf.last.setup, pf.last.side)
            if w_sig != p_sig:
                divergences[D.strftime("%H:%M")] = {
                    "windowed": w_sig,
                    "precomputed": p_sig,
                    "win_bars_1h_4h": (w_n1h, w_n4h),
                    "pre_bars_1h_4h": (pre_n1h, pre_n4h),
                }

        assert not divergences, (
            f"WindowedSignalSource ve PrecomputedSignalSource esit isinma baslangiciyla farkli sinyal uretti "
            f"(pre_total=({pre_n1h},{pre_n4h}), win_by_D={win_bar_counts}): {divergences}"
        )
    finally:
        view.close()
