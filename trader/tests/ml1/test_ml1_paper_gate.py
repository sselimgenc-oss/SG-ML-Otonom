"""ML1 kagit giris kapisi (trader_engine/ml1_gate.py + motor/kapi baglantisi).

En onemlisi egitim/hizmet PARITESI: gercek kagit motoru (HistoricalSource, MultiArmSignalSource, threshold=0 paketiyle her aday puanlanir)
sentetik gecmiste kosulur; canli hesaplanan ozellikler + puanlar ayni adaylar icin cevrimdisi hatla (scan + build_features + score) ayni
cikmali (<= 1e-6; ozellik matrisi float64 ve float32 kesitinde). Ag yok; var/history yok."""
from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("pyarrow")

import ml1_motor_destek as T  # noqa: E402

from trader_engine import ml1_gate as MG  # noqa: E402
from trader_ml.ml1 import data as D  # noqa: E402
from trader_ml.ml1 import groups as G  # noqa: E402
from trader_ml.ml1 import model as M  # noqa: E402

UTC = timezone.utc
TOL = 1e-6
K_BARS = MG.K_BARS


@pytest.fixture(scope="module")
def hist(tmp_path_factory):
    d = tmp_path_factory.mktemp("ml1_gate_hist") / "hist"
    T.write_history(d)
    return d


@pytest.fixture(scope="module")
def pkg0(tmp_path_factory):
    d = tmp_path_factory.mktemp("ml1_pkg0")
    return d / "ml1_package.json", T.write_package(d / "ml1_package.json", threshold=0.0)


def _ml1_cfg(pkg_path: Path) -> dict:
    return {"aktif": True, "paket_yolu": str(pkg_path)}             # tohum paket YOK (sifirdan ogrenme)


class _Capture:
    """Motor kosusu boyunca: gozlenen aday anahtarlari ve puanlama girdi tablolari (canli ozellikler)."""

    def __init__(self) -> None:
        self.observed: set[tuple] = set()
        self.frames: list[pd.DataFrame] = []


def _patched(mp, cap: _Capture) -> None:
    obs, sc, real_m = MG.Ml1Gate.observe, MG.M.score, MG.M

    def observe(self, pair, D_, tf, r, trig, h4):
        obs(self, pair, D_, tf, r, trig, h4)
        if r["setup"] in G.GRUPLAR:
            cap.observed.add((pair, f"{r['setup']}@{tf}", pd.Timestamp(D_), r["side"]))

    def score(pkg, df):
        cap.frames.append(df.copy())
        return sc(pkg, df)
    mp.setattr(MG.Ml1Gate, "observe", observe)
    mp.setattr(MG, "M", SimpleNamespace(load_package=real_m.load_package, score=score))     # yalniz kapinin kullandigi M: cevrimdisi hat etkilenmez


def _live_table(cap: _Capture) -> pd.DataFrame:
    f = pd.concat(cap.frames, ignore_index=True)
    f["decision_ts"] = pd.to_datetime(f["decision_ts"], utc=True)
    return f.drop_duplicates(["pair", "arm_id", "decision_ts", "side"]).set_index(["pair", "arm_id", "decision_ts", "side"]).sort_index()


def _off_table(f: pd.DataFrame) -> pd.DataFrame:
    f = f.copy()
    f["decision_ts"] = pd.to_datetime(f["decision_ts"], utc=True)
    return f.set_index(["pair", "arm_id", "decision_ts", "side"]).sort_index()


def _assert_close(a: np.ndarray, b: np.ndarray, what: str) -> None:
    both_nan = np.isnan(a) & np.isnan(b)
    assert np.array_equal(np.isnan(a), np.isnan(b)), f"{what}: NaN deseni farkli"
    bad = ~both_nan & ~(np.abs(a - b) <= TOL + TOL * np.abs(b))
    assert not bad.any(), f"{what}: {int(bad.sum())} deger {TOL} ustu; en buyuk fark {np.nanmax(np.abs(a - b)[~both_nan]):.3g}"


# =========================================================================================================== PARITE (motor <-> cevrimdisi)
@pytest.fixture(scope="module")
def cold_run(tmp_path_factory, hist, pkg0):
    """Soguk baslangic: motor START'ta bos tamponla baslar (konfluans ilk pencerelerde eksik sayilabilir)."""
    tmp = tmp_path_factory.mktemp("ml1_cold")
    cap = _Capture()
    mp = pytest.MonkeyPatch()
    _patched(mp, cap)
    try:
        eng = T.make_engine(tmp, hist, _ml1_cfg(pkg0[0]))
        eng.run_range(T.START, T.END)
        yield SimpleNamespace(eng=eng, cap=cap, dec=T.decisions(eng), pkg=pkg0[1])
    finally:
        mp.undo()


@pytest.fixture(scope="module")
def offline(hist, pkg0):
    return T.offline_scored(hist, pkg0[1], since=T.START + timedelta(minutes=1), until=T.END)


def _hours(tf: str) -> int:
    return {"1h": 1, "4h": 4}[tf]


@pytest.fixture(scope="module")
def warm_run(tmp_path_factory, hist, pkg0):
    """Sicak tampon: motor START-18s'de baslar; tampon cevrimdisi adaylarla (karar zamani <= baslangic) tohumlanir => konfluans TAM esit."""
    tmp = tmp_path_factory.mktemp("ml1_warm")
    start = T.START - timedelta(hours=18)                              # 4 Kasim 06:00 (onceki gunlerde aday var: tohum anlamli)
    end = start + timedelta(hours=12)
    full = T.offline_scored(hist, pkg0[1])
    cap = _Capture()
    mp = pytest.MonkeyPatch()
    _patched(mp, cap)
    try:
        eng = T.make_engine(tmp, hist, _ml1_cfg(pkg0[0]), start=start)
        eng.ml1.seed(full[full["decision_ts"] <= pd.Timestamp(start)])
        eng.run_range(start, end)
        yield SimpleNamespace(cap=cap, off=_off_table(full[(full["decision_ts"] > pd.Timestamp(start)) & (full["decision_ts"] <= pd.Timestamp(end))]))
    finally:
        mp.undo()


# =========================================================================================================== kapi birim testleri
def _frame(tf: str, pair: str, i: int, hist: Path, side="long", setup="T1", sda=1.5):
    """Gercek gecmisten (i. mum kapanisi karar) pencere + aday satiri."""
    trig, h4 = D.load_pair_tf(hist, pair, tf)
    delta = pd.Timedelta(tf)
    Dts = trig.index[i] + delta
    w = trig.iloc[max(0, i - 1499):i + 1]
    h4w = h4[h4.index + pd.Timedelta("4h") <= Dts].iloc[-1500:]
    px = float(trig["close"].iloc[i])
    r = {"setup": setup, "side": side, "planned_entry": px, "planned_stop": px * (0.99 if side == "long" else 1.01), "planned_target": None,
         "stop_dist_atr": sda}
    row = SimpleNamespace(signal=True, setup=setup, side=side, arm_id=f"{setup}@{tf}", tf=tf, pair=pair, bar_close_ts=Dts.to_pydatetime())
    return Dts.to_pydatetime(), r, w, h4w, SimpleNamespace(last=row)


def _observe(g: MG.Ml1Gate, tf, pair, i, hist, **kw):
    Dd, r, w, h4w, c = _frame(tf, pair, i, hist, **kw)
    g.observe(pair, Dd, tf, r, w, h4w)
    return Dd, c


I0 = 3000          # 1s mum indeksi (gecmis yeterince uzun)


def test_no_package_is_learning_phase_passes_every_eligible_candidate(hist, tmp_path, caplog):
    """Ogrenilmis paket yokken kapi HER uygun adayi gecirir (code None), puansiz: ml1_neden='ogrenme', ml1_skor yok; sira degismez."""
    g = MG.Ml1Gate({"paket_yolu": str(tmp_path / "yok.json")})
    Dd, c = _observe(g, "1h", "BTC/USDT", I0, hist)
    _, c2 = _observe(g, "1h", "BTC/USDT", I0, hist, setup="R1")
    with caplog.at_level(logging.INFO, logger="engine.ml1"):
        out = g.prepare("BTC/USDT", Dd, (c, c2))
    assert out == (c, c2)
    for cc in (c, c2):
        v = g.verdict(cc.last)
        assert v.code is None and v.ledger_reason is None and v.score is None
        assert v.features["ml1_neden"] == MG.OGRENME == "ogrenme" and "ml1_skor" not in v.features and "ml1_esik" not in v.features
        assert v.features["ml1_grup"] == G.group(cc.last.setup)
    assert g.counters["ml1_ogrenme"] == 2 and g.counters["ml1_paket_yok"] == 0 and g.counters["ml1_gecti"] == 2
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]        # paket yok = hata degil


def test_corrupt_package_files_also_mean_learning_phase_not_seed(hist, tmp_path):
    for k, mut in enumerate((lambda p: "{not json", lambda p: json.dumps({**p, "sha256": "0" * 64}), lambda p: json.dumps({**p, "schema": "x/9"}),
                             lambda p: json.dumps({**p, "threshold": None, "sha256": M.package_hash({**p, "threshold": None})}))):
        good = T.write_package(tmp_path / "iyi.json", threshold=0.5)
        path = tmp_path / f"bozuk{k}.json"
        path.write_text(mut(good), encoding="utf-8")
        g2 = MG.Ml1Gate({"paket_yolu": str(path)})
        Dd, c = _observe(g2, "1h", "BTC/USDT", I0, hist)
        g2.prepare("BTC/USDT", Dd, (c,))
        v = g2.verdict(c.last)
        assert v.code is None and v.features["ml1_neden"] == "ogrenme", k
    assert not hasattr(MG, "TOHUM_PAKET")                                  # depodaki tohum paket kavrami kalmadi


def test_runtime_package_mtime_reload_and_back_to_learning_when_removed(hist, tmp_path):
    rt = tmp_path / "rt" / "ml1_package.json"
    g = MG.Ml1Gate({"paket_yolu": str(rt)})
    Dd, c = _observe(g, "1h", "BTC/USDT", I0, hist)
    g.prepare("BTC/USDT", Dd, (c,))
    assert g.verdict(c.last).features["ml1_neden"] == "ogrenme" and g.verdict(c.last).code is None          # paket yok -> ogrenme
    # paket gelir: bir sonraki adimda (mtime/boyut degisti) o kullanilir
    p_rt = T.write_package(rt, threshold=1.5)
    g.end_step()
    Dd2, c2 = _observe(g, "1h", "BTC/USDT", I0 + 1, hist)
    g.prepare("BTC/USDT", Dd2, (c2,))
    v = g.verdict(c2.last)
    assert v.features["ml1_sha"] == p_rt["sha256"][:12] and v.code == MG.ESIK_ALTI and v.features["ml1_esik"] == 1.5
    assert "ml1_neden" not in v.features and v.score is not None
    T.write_package(rt, threshold=0.0)
    g.end_step()
    Dd3, c3 = _observe(g, "1h", "BTC/USDT", I0 + 2, hist)
    g.prepare("BTC/USDT", Dd3, (c3,))
    assert g.verdict(c3.last).code is None and g.verdict(c3.last).features["ml1_esik"] == 0.0
    # runtime bozulursa ya da silinirse: ogrenme asamasi (tohuma DONULMEZ)
    rt.write_text("bozuk", encoding="utf-8")
    g.end_step()
    Dd4, c4 = _observe(g, "1h", "BTC/USDT", I0 + 3, hist)
    g.prepare("BTC/USDT", Dd4, (c4,))
    assert g.verdict(c4.last).features["ml1_neden"] == "ogrenme" and g.verdict(c4.last).code is None
    rt.unlink()
    g.end_step()
    Dd5, c5 = _observe(g, "1h", "BTC/USDT", I0 + 4, hist)
    g.prepare("BTC/USDT", Dd5, (c5,))
    assert g.verdict(c5.last).features["ml1_neden"] == "ogrenme"


@pytest.mark.parametrize("paketli", [True, False])
def test_one_position_per_event_window(hist, tmp_path, paketli):
    """Bir olay = bir giris: hem suzme asamasinda hem OGRENME asamasinda (paket yok) ayni."""
    pk = tmp_path / "p.json"
    if paketli:
        T.write_package(pk, threshold=0.0)
    g = MG.Ml1Gate(_ml1_cfg(pk))
    res = []
    for k in range(6):                                              # 1s mumlari ardisik: bar_ts = I0 + k
        Dd, c = _observe(g, "1h", "BTC/USDT", I0 + k, hist)
        g.prepare("BTC/USDT", Dd, (c,))
        v = g.verdict(c.last)
        res.append(v.code)
        if k == 0:
            assert v.code is None
            g.note_entry("BTC/USDT", "long", "1h", Dd)             # onayli giris
        g.end_step()
    # giristen 1,2,3 mum sonra ayni olay; 4. mumda yeni olay
    assert res == [None, MG.AYNI_OLAY, MG.AYNI_OLAY, MG.AYNI_OLAY, None, None], res
    # ters yon / baska cift / baska tf ayni olay degil
    for pair, side, tf, ii in (("BTC/USDT", "short", "1h", I0 + 1), ("ETH/USDT", "long", "1h", I0 + 1), ("BTC/USDT", "long", "4h", 600)):
        g2 = MG.Ml1Gate(_ml1_cfg(pk))
        g2.note_entry("BTC/USDT", "long", "1h", _frame("1h", "BTC/USDT", I0, hist)[0])
        Dd, c = _observe(g2, tf, pair, ii, hist, side=side)
        g2.prepare(pair, Dd, (c,))
        if tf == "1h":
            assert g2.verdict(c.last).code is None, (pair, side, tf)


def test_highest_score_first_and_non_rule_arms_untouched(hist, tmp_path):
    pk = tmp_path / "p.json"
    T.write_package(pk, threshold=0.0, seed=1, scale=0.3)             # rastgele agirlik: adaylarin puanlari birbirinden farkli
    g = MG.Ml1Gate(_ml1_cfg(pk))
    Dd, ca = _observe(g, "1h", "BTC/USDT", I0, hist, setup="T1", sda=0.6)
    _, cb = _observe(g, "1h", "BTC/USDT", I0, hist, setup="MF1-YUTAN", sda=4.0)
    _, cc = _observe(g, "1h", "BTC/USDT", I0, hist, setup="R1", sda=2.5)
    m1 = SimpleNamespace(last=SimpleNamespace(signal=True, setup="M1", side="long", arm_id="M1@1h", tf="1h", pair="BTC/USDT", bar_close_ts=Dd))
    nosig = SimpleNamespace(last=SimpleNamespace(signal=False, setup="T1", side="long", arm_id="T1@1h", tf="1h", pair="BTC/USDT", bar_close_ts=Dd))
    out = g.prepare("BTC/USDT", Dd, (m1, ca, nosig, cb, cc))
    sc = {c.last.arm_id: g.verdict(c.last).score for c in (ca, cb, cc)}
    assert len(set(sc.values())) == 3 and g.verdict(m1.last) is None and g.verdict(nosig.last) is None
    assert out[0] is m1 and out[2] is nosig                                # kural kolu olmayan / sinyalsiz yuvalar yerinde
    got = [c.last.arm_id for c in (out[1], out[3], out[4])]
    assert got == sorted(sc, key=lambda a: -sc[a])                          # kural kolu adaylari puana gore (yuksek once)
    # giris sirasindan bagimsiz ayni sonuc
    g.end_step()
    out2 = g.prepare("BTC/USDT", Dd, (m1, cc, nosig, cb, ca))
    assert [c.last.arm_id for c in (out2[1], out2[3], out2[4])] == got


def test_scoring_error_is_fail_closed_and_never_raises(hist, tmp_path, monkeypatch):
    pk = tmp_path / "p.json"
    T.write_package(pk, threshold=0.0)
    g = MG.Ml1Gate(_ml1_cfg(pk))
    Dd, c = _observe(g, "1h", "BTC/USDT", I0, hist)
    monkeypatch.setattr(MG.M, "score", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("patladi")))
    assert g.prepare("BTC/USDT", Dd, (c,)) == (c,)
    assert g.verdict(c.last).code == MG.PAKET_YOK and g.counters["ml1_hata"] == 1
    # tamponda olmayan aday (observe cagrilmamis) de motoru durdurmaz
    c2 = SimpleNamespace(last=SimpleNamespace(signal=True, setup="T1", side="long", arm_id="T1@4h", tf="4h", pair="BTC/USDT", bar_close_ts=Dd))
    monkeypatch.undo()
    g.prepare("BTC/USDT", Dd, (c2,))
    assert g.verdict(c2.last).code == MG.PAKET_YOK


def test_warm_from_ledger_builds_buffer_and_event_window(tmp_path):
    from trader_core import ledger as L
    led = L.open_ledger(tmp_path / "l.sqlite", "learner", create=True)
    pv = led.init_params(T.pmap(), reason="strategy:test")
    now = datetime(2026, 11, 8, 12, tzinfo=UTC)

    def ev(pair, setup, tf, side, ts, action, skip, feats):
        from trader_core.ledger import DecisionEvent
        px = 100.0
        return DecisionEvent(bar_close_ts=ts, trigger_tf=tf, pair=pair, side=side, setup=setup, regime="trend_up", atr_ratio=1.0, rh=None, rl=None,
                             rh_touches=0, rl_touches=0, features={"atr_tf": 1.0, "stop_dist_atr": 1.0, "atr_4h": 2.0, "pullback_ema": 1, "ema_value": 99.0,
                                                                     "body_ratio": 0.5, **feats}, planned_entry=px, planned_stop=99.0, planned_target=None,
                             param_version_id=pv if isinstance(pv, int) else 1, veto_status="not_evaluated", veto_reason=None,
                             risk_allowed=True if action == "entered" else None, risk_reason=None, size_qty=1.0 if action == "entered" else None,
                             size_notional=100.0 if action == "entered" else None, size_margin=33.0 if action == "entered" else None,
                             size_risk_amount=1.0 if action == "entered" else None, leverage=3 if action == "entered" else None,
                             final_action=action, skip_reason=skip, arm_id=f"{setup}@{tf}")
    try:
        led.record_decision(ev("BTC/USDT", "T1", "1h", "long", now - timedelta(hours=2), "entered", None, {"ml1_skor": 0.7}))
        led.record_decision(ev("BTC/USDT", "MF1-YUTAN", "1h", "long", now - timedelta(hours=1), "skipped", "ml_filter", {"ml1_skor": 0.4}))
        led.record_decision(ev("BTC/USDT", "T1", "1h", "short", now - timedelta(hours=1), "skipped", "stop_width", {}))      # aday degil
        led.record_decision(ev("ETH/USDT", "T1", "1h", "long", now - timedelta(hours=3), "entered", None, {"ml1_neden": "ogrenme"}))   # ogrenme asamasi girisi
        g = MG.Ml1Gate({})
        assert g.warm(led, now) == 3
        assert set(g._buf["BTC/USDT"]) == {("T1@1h", pd.Timestamp(now - timedelta(hours=2)), "long"),
                                           ("MF1-YUTAN@1h", pd.Timestamp(now - timedelta(hours=1)), "long")}
        assert g._son_giris == {("BTC/USDT", "long", "1h"): now - timedelta(hours=2),
                                ("ETH/USDT", "long", "1h"): now - timedelta(hours=3)}      # ogrenme asamasi girisi de olay penceresini kurar
    finally:
        led.close()
    assert MG.Ml1Gate({}).warm(object(), now) == 0                      # defter okunamazsa bos baslar, firlatmaz


# =========================================================================================================== yapilandirma / baglanti
def test_config_switch_and_paper_only():
    import dataclasses

    from trader_engine.config import ConfigError, apply_overrides, load_cli_config
    from trader_engine.engine import _ml1_aktif
    cfg = load_cli_config(T.ROOT / "config", "learner", "paper")
    assert dict(cfg.ml1) == {"aktif": True, "risk_bantlari": {"aktif": True, "bantlar": [[0.50, 0.005], [0.60, 0.010], [0.70, 0.015]], "tavan": 0.015, "min_islem": 100, "ece_maks": 0.10, "kalibrasyon_pencere": 300}, "ogrenme": {"aktif": True, "kuru": False, "min_islem": 200, "min_islem_tf": 0, "esik": 0.50, "kiyas_min_n": 30, "kiyas_isaret_min": 0.85, "kiyas_dr_maks": 0.30, "kiyas_dusuk_agirlik": 0.5, "sinama_dilim": 4, "sinama_dilim_min": 25, "sinama_oos_oran": 0.5, "sinama_egitim_min": 80, "sinama_z0": 1.645, "sinama_z_artis": 0.30, "sinama_z_tavan": 3.0, "arsiv_sakla": 50, "kayma_esik": 0.25, "kayma_pencere": 200, "kayma_min_n": 50, "sinama_gercek_se_maks": 0.10, "tohum_golge": True, "kesif_oran": 0.10, "kesif_risk": 0.005, "kesif_maks_acik": 2, "kesif_tohum": 20261128}} and _ml1_aktif(cfg)
    assert not _ml1_aktif(apply_overrides(cfg, ml1={"aktif": False}))
    assert not _ml1_aktif(apply_overrides(cfg, ml1={}))
    assert not _ml1_aktif(dataclasses.replace(cfg, ml1={}))
    for mode in ("live", "testnet", "backtest"):                           # canli/testnet/backtest'te asla
        assert not _ml1_aktif(SimpleNamespace(mode=mode, ml1={"aktif": True}))
    for bad in ({"aktif": 1}, {"aktif": True, "x": 1}, {"paket_yolu": "a"}, "evet", {"aktif": True, "paket_yolu": ""},
                {"aktif": True, "tohum_yolu": "a.json"},                                     # tohum paket kavrami kalmadi
                {"aktif": True, "ogrenme": {"min_islem": 0}}, {"aktif": True, "ogrenme": {"min_islem": 1.5}},
                {"aktif": True, "ogrenme": {"min_islem_tf": -1}}, {"aktif": True, "ogrenme": {"esik": 1.0}},
                {"aktif": True, "ogrenme": {"esik": 0}}, {"aktif": True, "ogrenme": {"n0": 5000.0}}):
        with pytest.raises(ConfigError):
            apply_overrides(cfg, ml1=bad)
    ok = apply_overrides(cfg, ml1={"aktif": True, "ogrenme": {"aktif": True, "min_islem": 50, "min_islem_tf": 10, "esik": 0.55}})
    assert ok.ml1["ogrenme"]["min_islem"] == 50 and ok.ml1["ogrenme"]["min_islem_tf"] == 10
    from trader_engine.errors import LiveExecutionDisabledError
    with pytest.raises(LiveExecutionDisabledError):
        load_cli_config(T.ROOT / "config", "learner", "live")


def test_risk_bantlari_tavan_taban_riskini_asmaz():
    """01.12 aksam sahip karari: taban %1; bantlar tabana gore 0,5x/1x/1,5x, tavan 1,5x; ML1 riski kilitli azami islem riskini (%2) asamaz, bantlar monoton."""
    import json as _j
    from pathlib import Path as _P
    cfg = _j.loads((_P(__file__).resolve().parents[2] / "config" / "engine.paper.json").read_text(encoding="utf-8"))
    rb, base = cfg["ml1"]["risk_bantlari"], cfg["risk"]["target_trade_risk"]
    assert base == 0.01 and rb["tavan"] == 0.015 and all(0 < r <= rb["tavan"] <= 0.02 for _, r in rb["bantlar"])
    assert [r for _, r in rb["bantlar"]] == [0.005, 0.010, 0.015]
    assert [r for _, r in rb["bantlar"]] == sorted(r for _, r in rb["bantlar"])
