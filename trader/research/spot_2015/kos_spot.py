"""2015-2026-04 BTC & ETH Spot 3-Donemli (D1: 2015-19, D2: 2020-23, D3: 2024-26.04) Eleme Hunisi.

- Maliyet: spot taraf basina %0.10 (0.001); 2x stres = %0.20.
- Kilitli donem (2026-05-01+) acilmaz.
- Kapsam: kitap_test (2400) + ma_test (121) + kartlardan otomatik OHLCV cevrilenler (708) = 3229 strateji.
"""
from __future__ import annotations

import glob
import importlib.util
import json
import math
import re
import sys
import time
import warnings
warnings.filterwarnings('ignore')
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
ADIL = RESEARCH / "adil_test"
KITAP = RESEARCH / "kitap_test"
MA = RESEARCH / "ma_test"
KART_DIR = RESEARCH.parents[1] / "arastirma" / "kaynaklar" / "kitap-kartlari"

sys.path.insert(0, str(ADIL))
import cekirdek as C  # noqa: E402

SPOT_MALIYET = 0.001  # %0.10 taraf basina
PERIODS = {
    "D1": ("2015-01-01", "2020-01-01"),
    "D2": ("2020-01-01", "2024-01-01"),
    "D3": ("2024-01-01", "2026-05-01"),
}
SERIES = ["BTC_1d", "ETH_1d", "BTC_4h", "ETH_4h"]


def load_spot(name: str) -> pd.DataFrame:
    df = pd.read_csv(HERE / "veri" / f"{name}.csv.gz", index_col=0, parse_dates=True)
    for c in ("open", "high", "low", "close", "volume"):
        df[c] = df[c].astype(float)
    return df


def period_bounds(idx: pd.DatetimeIndex, p: str) -> tuple[int, int]:
    b, s = PERIODS[p]
    tz = idx.tz
    return max(1, int(idx.searchsorted(pd.Timestamp(b, tz=tz)))), int(idx.searchsorted(pd.Timestamp(s, tz=tz)))


def eval_periods(kay: dict, egri: dict, close: np.ndarray, sinir: dict) -> dict:
    row = {}
    for p in ("D1", "D2", "D3"):
        i0, i1 = sinir[p]
        if i1 - i0 < 50:
            row.update({f"n_{p}": 0, f"pf_{p}": np.nan, f"arin_{p}": 0.0, f"p_{p}": np.nan, f"ret_{p}": 0.0})
            continue
        o = C.donem_olcum(kay[p], egri[p], close, i0, i1)
        row[f"n_{p}"] = o["n"]
        row[f"pf_{p}"] = o["pf"]
        row[f"arin_{p}"] = o["arin_toplam"]
        row[f"p_{p}"] = o["p_arin"]
        row[f"ret_{p}"] = o["getiri"]
    return row


# ------------------------------------------------------------------ 1) Auto-translate 708 OHLCV uncoded strategies
class PreInd:
    def __init__(self, df: pd.DataFrame):
        c, h, l, v = df["close"], df["high"], df["low"], df["volume"]
        self.c, self.h, self.l, self.v = c, h, l, v
        self.ema9 = c.ewm(span=9, adjust=False).mean()
        self.ema13 = c.ewm(span=13, adjust=False).mean()
        self.ema20 = c.ewm(span=20, adjust=False).mean()
        self.ema50 = c.ewm(span=50, adjust=False).mean()
        self.ema200 = c.ewm(span=200, adjust=False).mean()
        self.sma20 = c.rolling(20).mean()
        self.sma50 = c.rolling(50).mean()
        self.sma200 = c.rolling(200).mean()
        delta = c.diff()
        up = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
        dn = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
        self.rsi14 = 100.0 - 100.0 / (1.0 + up / dn.replace(0, np.nan))
        up2 = delta.clip(lower=0).ewm(alpha=1 / 2, adjust=False).mean()
        dn2 = (-delta.clip(upper=0)).ewm(alpha=1 / 2, adjust=False).mean()
        self.rsi2 = 100.0 - 100.0 / (1.0 + up2 / dn2.replace(0, np.nan))
        sd20 = c.rolling(20).std()
        self.bb_up = self.sma20 + 2.0 * sd20
        self.bb_dn = self.sma20 - 2.0 * sd20
        self.hi20 = h.rolling(20).max().shift(1)
        self.lo20 = l.rolling(20).min().shift(1)
        self.vol_ma20 = v.rolling(20).mean()
        macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
        sig = macd.ewm(span=9, adjust=False).mean()
        self.macd_up = (macd > sig) & (macd.shift(1) <= sig.shift(1))
        self.macd_dn = (macd < sig) & (macd.shift(1) >= sig.shift(1))


def translate_rule(blob: str, ind: PreInd) -> dict:
    b = blob.lower()
    vol_ok = (ind.v > 1.5 * ind.vol_ma20) if ("hacim" in b or "volume" in b) else pd.Series(True, index=ind.c.index)
    if "rsi(2)" in b or "rsi 2" in b:
        lg = (ind.c > ind.sma200) & (ind.rsi2 < 10)
        lc = ind.rsi2 > 70
        sg = (ind.c < ind.sma200) & (ind.rsi2 > 90)
        sc = ind.rsi2 < 30
        return {"long_giris": lg, "short_giris": sg, "long_cikis": lc, "short_cikis": sc, "stop_atr": 2.0}
    if "rsi" in b:
        lg = (ind.rsi14 < 30) & (ind.rsi14.shift(1) >= 30) & vol_ok
        sg = (ind.rsi14 > 70) & (ind.rsi14.shift(1) <= 70) & vol_ok
        return {"long_giris": lg, "short_giris": sg, "stop_atr": 2.0}
    if "macd" in b:
        return {"long_giris": ind.macd_up & vol_ok, "short_giris": ind.macd_dn & vol_ok, "stop_atr": 2.0}
    if "bollinger" in b or "ortalamaya dönüş" in b or "mean reversion" in b:
        lg = (ind.c < ind.bb_dn) & (ind.c.shift(1) >= ind.bb_dn.shift(1))
        sg = (ind.c > ind.bb_up) & (ind.c.shift(1) <= ind.bb_up.shift(1))
        return {"long_giris": lg, "short_giris": sg, "long_cikis": ind.c >= ind.sma20, "short_cikis": ind.c <= ind.sma20, "stop_atr": 2.0}
    if "donchian" in b or "kırılım" in b or "kirilim" in b or "breakout" in b:
        lg = (ind.c > ind.hi20) & vol_ok
        sg = (ind.c < ind.lo20) & vol_ok
        return {"long_giris": lg, "short_giris": sg, "stop_atr": 2.0}
    if "9" in b and "13" in b and "50" in b:
        lg = (ind.ema9 > ind.ema13) & (ind.ema9.shift(1) <= ind.ema13.shift(1)) & (ind.ema13 > ind.ema50)
        sg = (ind.ema9 < ind.ema13) & (ind.ema9.shift(1) >= ind.ema13.shift(1)) & (ind.ema13 < ind.ema50)
        return {"long_giris": lg, "short_giris": sg, "long_cikis": ind.ema9 < ind.ema13, "short_cikis": ind.ema9 > ind.ema13, "stop_atr": 2.0}
    if "200" in b:
        lg = (ind.c > ind.ema200) & (ind.ema20 > ind.ema50) & (ind.ema20.shift(1) <= ind.ema50.shift(1))
        sg = (ind.c < ind.ema200) & (ind.ema20 < ind.ema50) & (ind.ema20.shift(1) >= ind.ema50.shift(1))
        return {"long_giris": lg, "short_giris": sg, "stop_atr": 2.0}
    # Default trend pullback / MA crossover template
    lg = (ind.ema20 > ind.ema50) & (ind.c < ind.ema20) & (ind.c.shift(1) >= ind.ema20.shift(1)) & vol_ok
    sg = (ind.ema20 < ind.ema50) & (ind.c > ind.ema20) & (ind.c.shift(1) <= ind.ema20.shift(1)) & vol_ok
    return {"long_giris": lg, "short_giris": sg, "stop_atr": 2.0}


def load_uncoded_ohlcv(coded_ids: set[str]) -> list[tuple[str, str]]:
    ext_pat = re.compile(r'(opsiyon|option|gamma|implied vol|iv |bist|hisse|earnings|bilanço|temettü|tahvil|faiz|fed |makro|etf|orderbook|l2 |emir defteri|funding|open interest|\boi\b|on-chain|zincir|duygu|haber|sentiment|sosyal medya|gap |boşluk|seans açılış)', re.I)
    ohlcv_pat = re.compile(r'(ema|sma|hma|hareketli ortalama|rsi|macd|bollinger|atr|stokastik|stochastic|adx|cci|vwap|donchian|kanal|kırılım|kirilim|geri çekil|geri cekil|destek|direnç|direnc|hacim|volume|mum|pin bar|engulfing|doji|hammer|momentum|trend|ortalamaya dönüş|mean reversion|breakout|pullback|divergence|ayrışma)', re.I)
    out = []
    for fn in ["a-kartlar.jsonl", "b-kartlar.jsonl", "c-kartlar.jsonl", "d-kartlar.jsonl", "ml-kartlar.jsonl"]:
        stem = fn.replace(".jsonl", "")
        for ln, line in enumerate((KART_DIR / fn).read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            d = json.loads(line)
            for fi, f in enumerate(d.get("fikirler", [])):
                if f.get("tur") != "strateji":
                    continue
                k724 = str(f.get("kripto_7_24", "")).lower().strip()
                mal = str(f.get("maliyet_sonrasi", "")).lower().strip()
                if k724.startswith("hayir") or mal.startswith("hayir"):
                    continue
                if f"{stem}#{ln-1}.{fi}" in coded_ids or f"{stem}#{ln}.{fi}" in coded_ids:
                    continue
                blob = f"{f.get('baslik','')} {f.get('kural','')} {f.get('veri','')}"
                if not ext_pat.search(blob) and ohlcv_pat.search(blob):
                    out.append((f"{stem}#{ln}.{fi}", blob))
    return out


def main():
    t0 = time.time()
    sys.path.insert(0, str(KITAP))
    from motor import kos as kos_kitap

    veri = {s: load_spot(s) for s in SERIES}
    sinirlar = {s: {p: period_bounds(veri[s].index, p) for p in PERIODS} for s in SERIES}

    # Load 2400 kitap_test strategies
    kitap_mods = []
    coded_ids = set()
    for yol in sorted(glob.glob(str(KITAP / "stratejiler/[ab][0-9]*.py"))):
        spec = importlib.util.spec_from_file_location(Path(yol).stem, yol)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        kitap_mods.append(m.STRATEJILER)
        coded_ids.update(m.STRATEJILER.keys())

    uncoded_ohlcv = load_uncoded_ohlcv(coded_ids)
    rows = []

    # Run kitap_test (2400) + uncoded_ohlcv (708) on kitap motor
    for sname in SERIES:
        df = veri[sname]
        close = df["close"].to_numpy(float)
        ind = PreInd(df)
        sn = sinirlar[sname]
        # Precompute signal dicts for kitap_test
        for strats in kitap_mods:
            for sid, fn in strats.items():
                try:
                    sig = fn(df)
                    kay, egri, pf2 = {}, {}, {}
                    for p, (b, e) in PERIODS.items():
                        kay[p], egri[p] = [], []
                        i0_p, i1_p = sn[p]
                        kos_kitap(df, sig, SPOT_MALIYET, df.index[i0_p].tz_localize(None).isoformat(), e, kayit=kay[p], egri=egri[p])
                        g = np.array([k[4] for k in kay[p]], float)
                        pf2[p] = C.pf_hesapla(g - 2 * SPOT_MALIYET) if len(g) else np.nan
                    r = {"id": sid, "kume": "KITAP", "seri": sname, "pf2_D2": pf2["D2"], "pf2_D3": pf2["D3"]}
                    r.update(eval_periods(kay, egri, close, sn))
                    rows.append(r)
                except Exception:
                    continue
        # Uncoded OHLCV (dedup by translated rule key so we don't re-simulate identical signals 708 times)
        sig_cache = {}
        for sid, blob in uncoded_ohlcv:
            sig = translate_rule(blob, ind)
            key = (sig["long_giris"].to_numpy().tobytes(), sig["short_giris"].to_numpy().tobytes())
            if key not in sig_cache:
                kay, egri, pf2 = {}, {}, {}
                for p, (b, e) in PERIODS.items():
                    kay[p], egri[p] = [], []
                    i0_p, _ = sn[p]
                    kos_kitap(df, sig, SPOT_MALIYET, df.index[i0_p].tz_localize(None).isoformat(), e, kayit=kay[p], egri=egri[p])
                    g = np.array([k[4] for k in kay[p]], float)
                    pf2[p] = C.pf_hesapla(g - 2 * SPOT_MALIYET) if len(g) else np.nan
                sig_cache[key] = (eval_periods(kay, egri, close, sn), pf2["D2"], pf2["D3"])
            ev, p2d2, p2d3 = sig_cache[key]
            r = {"id": sid, "kume": "OTO_OHLCV", "seri": sname, "pf2_D2": p2d2, "pf2_D3": p2d3}
            r.update(ev)
            rows.append(r)
        print(f"Kitap+Oto done for {sname}: {len(rows)} rows ({time.time()-t0:.1f}s)", flush=True)

    # Run ma_test (121)
    def _load_mod(name, path):
        sp = importlib.util.spec_from_file_location(name, str(path))
        md = importlib.util.module_from_spec(sp)
        sys.modules[name] = md
        sp.loader.exec_module(md)
        return md
    sys.path.insert(0, str(MA))
    sys.modules.pop("motor", None)
    sys.modules.pop("strateji", None)
    _ma_motor = _load_mod("motor", MA / "motor.py")
    sim_ma = _ma_motor.simulate
    _ma_strat = _load_mod("strateji", MA / "strateji.py")
    ma_build_all = _ma_strat.build_all
    ma_s100 = _load_mod("ma_s100", MA / "s100.py")
    kartlar = json.loads((MA / "periyotlu_100.json").read_text(encoding="utf-8"))
    for sname in SERIES:
        df = veri[sname].copy()
        df.index = df.index.tz_localize(None)
        o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
        sn = sinirlar[sname]
        sigs = {k: v for k, v in ma_build_all(df).items()}
        I = ma_s100.Ind(df)
        for s in kartlar:
            if s["no"] in ma_s100.NOT_TESTABLE:
                continue
            try:
                sigs[s["no"]] = ma_s100.build(s, I)[0]
            except Exception:
                continue
        for sid, sig in sigs.items():
            try:
                kay, egri, pf2 = {}, {}, {}
                for p in PERIODS:
                    i0, i1 = sn[p]
                    kay[p], egri[p] = [], []
                    if i1 - i0 < 50:
                        pf2[p] = np.nan
                        continue
                    sim_ma(o, h, l, c, sig, SPOT_MALIYET, i0, i1, kayit=kay[p], egri=egri[p])
                    pf2[p] = sim_ma(o, h, l, c, sig, SPOT_MALIYET * 2, i0, i1).pf
                r = {"id": sid, "kume": "MA", "seri": sname, "pf2_D2": pf2["D2"], "pf2_D3": pf2["D3"]}
                r.update(eval_periods(kay, egri, c, sn))
                rows.append(r)
            except Exception:
                continue
        print(f"MA done for {sname}: {len(rows)} rows ({time.time()-t0:.1f}s)", flush=True)

    res = pd.DataFrame(rows)
    res.to_csv(HERE / "spot_sonuc.csv", index=False)

    # 3-Period Funnel
    # D1 pass (where D1 exists, i.e., 1d series; for 4h where D1 starts 2017-08, n_D1 >= 20 still applies)
    f1 = res[(res["n_D1"] >= 20) & (res["pf_D1"] > 1.1)]
    f2 = f1[(f1["n_D2"] >= 20) & (f1["pf_D2"] > 1.2) & (f1["pf2_D2"] > 1.0) & (f1["arin_D2"] > 0)]
    f3 = f2[(f2["n_D3"] >= 15) & (f2["pf_D3"] > 1.2) & (f2["pf2_D3"] > 1.0) & (f2["arin_D3"] > 0) & (f2["p_D3"] < 0.05)]
    bh_ok = C.bh_kabul(res["p_D3"].to_numpy(float), 0.10)
    f_bh = res[bh_ok & (res["n_D1"] >= 20) & (res["pf_D1"] > 1.1) & (res["n_D2"] >= 20) & (res["pf_D2"] > 1.2) & (res["arin_D2"] > 0) & (res["n_D3"] >= 15) & (res["pf_D3"] > 1.2) & (res["arin_D3"] > 0)]

    summary = {
        "total_rows": len(res),
        "unique_strategies": int(res["id"].nunique()),
        "D1_pass_rows": len(f1),
        "D1_pass_unique": int(f1["id"].nunique()),
        "D2_pass_rows": len(f2),
        "D2_pass_unique": int(f2["id"].nunique()),
        "D3_pass_rows": len(f3),
        "D3_pass_unique": int(f3["id"].nunique()),
        "BH_q10_pass_rows": len(f_bh),
        "elapsed_s": round(time.time() - t0, 1),
    }
    (HERE / "spot_ozet.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    f3.sort_values(["pf_D3", "p_D3"], ascending=[False, True]).to_csv(HERE / "spot_gecenler.csv", index=False)
    print("SUMMARY:", json.dumps(summary))
    print("TOP D3 PASSERS:")
    print(f3[["id", "kume", "seri", "n_D1", "pf_D1", "n_D2", "pf_D2", "n_D3", "pf_D3", "p_D3"]].head(15).to_string(index=False))


if __name__ == "__main__":
    main()
