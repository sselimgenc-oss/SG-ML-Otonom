"""Adil test koşusu. Kullanım (bu dizinde):  python3 kos.py MA   |   python3 kos.py A   |   python3 kos.py B

Her strateji × seri için iç (2020-2023) ve dış (2024-veri sonu) dönemde motoru çalıştırır, işlem kaydından
ölçümleri hesaplar ve cikti/olcum_<OTURUM>.csv ile cikti/kos_<OTURUM>.json yazar. KARAR VERMEZ; karar karar.py'dedir.
Strateji kodu ve motor, önceki testlerle AYNIDIR (kitap_test/, ma_test/); yalnız veri dondurulmuş ortak veridir (veri/).
Hiçbir parametre, eşik ya da strateji bu betikte değiştirilmez.
"""
from __future__ import annotations
import glob, importlib.util, json, os, platform, sys, time
from pathlib import Path
import numpy as np
import pandas as pd
import cekirdek as C

HERE = Path(__file__).resolve().parent
KITAP, MA = HERE.parent / "kitap_test", HERE.parent / "ma_test"
KITAP_SERI = [("BTC_1d", "BTC", 0.0007), ("BTC_4h", "BTC", 0.0007), ("XAU_1d", "XAU", 0.0003),
              ("SPX_1d", "SPX", 0.0003), ("BRENT_1d", "BRENT", 0.0003)]          # önceki A/B testinin 5 serisi
MA_SERI = [("BTC_1d", "BTC", 0.0007), ("BTC_4h", "BTC", 0.0007), ("ETH_1d", "ETH", 0.0007), ("ETH_4h", "ETH", 0.0007),
           ("XAU_1d", "XAU", 0.0003), ("BRENT_1d", "BRENT", 0.0003), ("SPX_1d", "SPX", 0.0003)]   # önceki MA testinin 7 serisi


def satir_yaz(sid, kume, seri, enstruman, nedensel, kay, egri, kay2x_pf, mdd, close, sinir):
    r = {"id": sid, "kume": kume, "seri": seri, "enstruman": enstruman, "nedensel": bool(nedensel),
         "imza": C.imza(kay["IC"], kay["DIS"])}
    for d in ("IC", "DIS"):
        o = C.donem_olcum(kay[d], egri[d], close, *sinir[d])
        for k, v in o.items(): r[f"{k}_{d.lower()}"] = v
        r[f"pf_stres_{d.lower()}"] = kay2x_pf[d]; r[f"maks_dusus_{d.lower()}"] = mdd[d]
    return r


# ------------------------------------------------------------------ kitap (A, B)
def _ayni(a, b, n, idx):
    """İleriye bakma denetimi: tam veriyle ve sondan KESIM_BAR bar kesilmiş veriyle hesaplanan sinyal, ortak geçmişte aynı mı."""
    if (a is None) != (b is None): return False
    if a is None: return True
    x = pd.Series(a, index=idx).fillna(False).astype(bool).to_numpy()[:n]
    y = pd.Series(b, index=idx[:n]).fillna(False).astype(bool).to_numpy()
    return bool((x == y).all())


def kos_kitap(onek: str):
    os.chdir(KITAP); sys.path.insert(0, str(KITAP))
    from motor import kos
    veri = {ad: C.veri_yukle(ad) for ad, _, _ in KITAP_SERI}
    satir, hata, kodlanmadi = [], [], 0
    for yol in sorted(glob.glob(f"stratejiler/{onek}[0-9]*.py")):
        spec = importlib.util.spec_from_file_location(Path(yol).stem, yol); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        kodlanmadi += len(m.KODLANMADI)
        for sid, f in m.STRATEJILER.items():
            for ad, ens, mal in KITAP_SERI:
                df = veri[ad]; idx = df.index; n = len(df) - C.KESIM_BAR
                try:
                    s = f(df.copy()); s2 = f(df.iloc[:n].copy())
                    nedensel = all(_ayni(s.get(k), s2.get(k), n, idx) for k in ("long_giris", "short_giris", "long_cikis", "short_cikis")) \
                        and all(s.get(k) == s2.get(k) for k in ("stop_atr", "hedef_atr", "ters_sinyalde_cik"))
                    kay, egri, pf2, mdd, sinir = {}, {}, {}, {}, {}
                    for d, (b, e) in C.DONEM.items():
                        kay[d], egri[d] = [], []; r = kos(df, s, mal, b, e, kayit=kay[d], egri=egri[d])
                        assert r["n"] == len(kay[d])
                        g = np.array([k[4] for k in kay[d]], float)
                        pf2[d] = C.pf_hesapla(g - 2 * mal * (C.MALIYET_KAT - 1)) if len(g) else np.nan   # motor maliyeti toplamsal: 2×maliyet/işlem
                        mdd[d] = r["maks_dusus"]; sinir[d] = C.donem_sinir(idx, d)
                    satir.append(satir_yaz(sid, onek.upper(), ad, ens, nedensel, kay, egri, pf2, mdd, df.close.to_numpy(float), sinir))
                except Exception as ex:
                    hata.append({"id": sid, "seri": ad, "hata": repr(ex)[:200]})
        print("tamam:", yol, "satır", len(satir), "hata", len(hata), flush=True)
    return satir, hata, {"kodlanmadi": kodlanmadi}


# ------------------------------------------------------------------ MA (G/F/E ve S001-S100)
def _sig_ayni(a, b, n):
    for k in ("ev_up", "ev_dn", "allow_long", "allow_short", "trail_up_exit", "trail_dn_exit"):
        if not (getattr(a, k).to_numpy(bool)[:n] == getattr(b, k).to_numpy(bool)).all(): return False
    if a.mode != b.mode or a.eq_filter != b.eq_filter: return False
    return bool(np.allclose(a.atr.to_numpy(float)[:n], b.atr.to_numpy(float), rtol=1e-9, atol=0, equal_nan=True))


def kos_ma():
    os.chdir(MA); sys.path.insert(0, str(MA))
    from motor import simulate
    from strateji import build_all
    import s100
    kartlar = json.loads((MA / "periyotlu_100.json").read_text(encoding="utf-8"))
    satir, hata, edilemedi = [], [], dict(s100.NOT_TESTABLE)
    for ad, ens, mal in MA_SERI:
        df = C.veri_yukle(ad); df.index = df.index.tz_localize(None)      # ma_test tz'siz dizin kullanır
        df = df[["open", "high", "low", "close"]].astype(float)
        n = len(df) - C.KESIM_BAR; dk = df.iloc[:n]
        tam = {("MA_G", k): v for k, v in build_all(df).items()}; kes = {("MA_G", k): v for k, v in build_all(dk).items()}
        I, Ik = s100.Ind(df), s100.Ind(dk)
        for s in kartlar:
            if s["no"] in s100.NOT_TESTABLE: continue
            try:
                tam[("MA_S", s["no"])] = s100.build(s, I)[0]; kes[("MA_S", s["no"])] = s100.build(s, Ik)[0]
            except Exception as ex:
                edilemedi[s["no"]] = f"uygulama hatası: {ex}"
        o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
        for (kume, sid), sig in tam.items():
            try:
                kay, egri, pf2, mdd, sinir = {}, {}, {}, {}, {}
                for d in C.DONEM:
                    i0, i1 = C.donem_sinir(df.index, d); sinir[d] = (i0, i1)
                    kay[d], egri[d] = [], []; r = simulate(o, h, l, c, sig, mal, i0, i1, kayit=kay[d], egri=egri[d])
                    assert r.n == len(kay[d])
                    pf2[d] = simulate(o, h, l, c, sig, mal * C.MALIYET_KAT, i0, i1).pf      # maliyet çarpımsal + F6 sermaye filtresi: yeniden koşulur
                    mdd[d] = r.mdd
                satir.append(satir_yaz(sid, kume, ad, ens, _sig_ayni(sig, kes[(kume, sid)], n), kay, egri, pf2, mdd, c, sinir))
            except Exception as ex:
                hata.append({"id": sid, "seri": ad, "hata": repr(ex)[:200]})
        print("tamam:", ad, "satır", len(satir), "hata", len(hata), flush=True)
    return satir, hata, {"test_edilemedi": edilemedi}


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("MA", "A", "B"):
        raise SystemExit("Kullanım: python3 kos.py MA|A|B")
    ot = sys.argv[1]; t0 = time.time(); C.CIKTI.mkdir(exist_ok=True)
    satir, hata, ek = kos_ma() if ot == "MA" else kos_kitap(ot.lower())
    R = pd.DataFrame(satir); R.insert(0, "oturum", ot)
    R.to_csv(C.CIKTI / f"olcum_{ot}.csv", index=False, float_format="%.10g")
    man = json.loads((C.VERI / "MANIFEST.json").read_text(encoding="utf-8"))
    ozet = {"oturum": ot, "strateji": int(R.id.nunique()), "satir": int(len(R)), "hata": hata, **ek,
            "nedensel_olmayan_satir": int((~R.nedensel).sum()),
            "veri_sha256": {k: v["sha256"] for k, v in man.items()},
            "surum": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__},
            "sure_sn": round(time.time() - t0, 1)}
    json.dump(ozet, open(C.CIKTI / f"kos_{ot}.json", "w"), ensure_ascii=False, indent=1)
    print(f"BİTTİ {ot}: {ozet['strateji']} strateji, {ozet['satir']} satır, {len(hata)} hata, "
          f"nedensel olmayan {ozet['nedensel_olmayan_satir']} satır, {ozet['sure_sn']} sn")
    print("Yazıldı:", C.CIKTI / f"olcum_{ot}.csv", "ve", C.CIKTI / f"kos_{ot}.json")
