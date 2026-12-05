"""T5: parametre duyarliligi. Parametreli kopyalar saglamlik/stratejiler_p/ altinda."""
import sys, os, json, glob
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from saglamlik.ortak import *
from saglamlik import senaryo

MULT = [0.8, 0.9, 1.1, 1.2]
def spec_param(kod):
    kn = kod[3:]
    for f in glob.glob(f"{D1}/spec/*.jsonl"):
        for l in open(f):
            d = json.loads(l)
            if str(d.get("kural_no")) == kn: return d
    raise KeyError(kod)

def liste(kod):
    """sec.3.2: sayisal parametreler + fable_ekleri(sayi iceren)"""
    import re
    d = spec_param(kod); L = []
    for k, v in (d.get("parametreler") or {}).items():
        if isinstance(v, (int, float)) and not isinstance(v, bool): L.append((k, v))
    for i, fe in enumerate(d.get("fable_ekleri") or []):
        m = re.search(r"\d+(?:\.\d+)?", str(fe.get("deger", "")))
        if m: L.append((f"fe{i}", float(m.group()) if "." in m.group() else int(m.group())))
    return L

def grid(taban, ad, periyot):
    out = []
    isint = isinstance(taban, int)
    for m in MULT:
        if isint:
            v = round(taban * m)
            if v == taban: v = taban + {0.8: -2, 0.9: -1, 1.1: 1, 1.2: 2}[m]
            v = max(2 if periyot else 1, v)
        else:
            v = taban * m
        out.append((m, v))
    seen = set(); res = []
    for m, v in out:
        if v == taban or v in seen: continue
        seen.add(v); res.append((m, v))
    return res

def _var(args):
    kod, sembol, tf, par = args
    m = mod_yukle("pa_" + kod[3:], "saglamlik.stratejiler_p")
    base = dict(m.PARAM)
    m.PARAM.clear(); m.PARAM.update(par)
    df = veri.yukle(sembol, tf); s = m.sinyal(df.copy())
    fon = fon_dizi(sembol, df)
    eq, r, y, g, c = kos_sc(df, s, m.META, "S2", fon)
    return r, y, g, c

def dogrula(kod):
    """Parametreli kopya taban degerlerle orijinalle ayni islem listesini vermeli."""
    ok = True
    for sembol, tf in (("BTCUSDT", "1h"), ("BTCUSDT", "1d")):
        df = veri.yukle(sembol, tf)
        a = mod_yukle("pa_" + kod[3:]); b = mod_yukle("pa_" + kod[3:], "saglamlik.stratejiler_p")
        ra = motor.kos(df, a.sinyal(df.copy()), a.META.get("giris_tipi", "kapanis"), gec(a.META, df), a.META.get("max_birim", 3))
        rb = motor.kos(df, b.sinyal(df.copy()), b.META.get("giris_tipi", "kapanis"), gec(b.META, df), b.META.get("max_birim", 3))
        for x, y in zip(ra[1:], rb[1:]):
            if not (len(x) == len(y) and (x == y).all()): ok = False
        print("dogrulama", kod, sembol, tf, len(ra[1]), ok)
    return ok

# kod -> {parametre: (PARAM anahtari, periyot_mu)}; esleme elle yapildi (sec.3.3), digerleri T5_eslenmeyen'e
ESLEME = {"PA_3110": {"N_giris": True, "N_cikis": True}}
ESLENMEYEN = [("PA_3110", "fe1", 20, "fable_ekleri deger 'none; only the 20-bar channel exit': ayni 20 literali N_cikis ile ayni; ikinci bagimsiz parametre olarak konumlandirilamaz (belirsiz)")]

def main():
    k = pd.read_csv(f"{OUT}/T8_config.csv"); k = k[k.gecti][["kod", "tf", "sinif"]]
    k7 = pd.read_csv(f"{OUT}/T7_config.csv")[["kod", "tf", "sinif"]]  # T7 yumusak: elemez
    k = k.merge(k7, on=["kod", "tf", "sinif"])
    rows_v, rows_c, esl = [], [], []
    for kod in sorted(k.kod.unique()):
        L = liste(kod); map_ = ESLEME.get(kod, {})
        ver_ok = dogrula(kod) if map_ else False
        for kd, p, v, sb in ESLENMEYEN:
            if kd == kod: esl.append(dict(kod=kod, parametre=p, deger=v, sebep=sb))
        for p, v in L:
            if p not in map_ and not any(e["parametre"] == p and e["kod"] == kod for e in esl):
                esl.append(dict(kod=kod, parametre=p, deger=v, sebep="PARAM'a baglanamadi"))
        for _, r in k[k.kod == kod].iterrows():
            tf, sinif = r.tf, r.sinif
            base = {p: v for p, v in L if p in map_}
            def pooled(par):
                with Pool(4) as pool:
                    res = pool.map(_var, [(kod, s, tf, par) for s in SEMBOLLER[sinif]])
                rr = np.concatenate([x[0] for x in res]); return len(rr), pf(rr), (rr.mean() if len(rr) else 0.0)
            n0, PF0, _ = pooled(base)
            vv = []
            for p, tb in base.items():
                for m, v in grid(tb, p, map_[p]):
                    par = dict(base); par[p] = v; n, pfv, ort = pooled(par)
                    vv.append(dict(kod=kod, tf=tf, sinif=sinif, parametre=p, taban=tb, carpan=m, deger=v, n=n, PF_v=pfv, ort_v=ort))
            V = pd.DataFrame(vv); rows_v.append(V)
            nd = []
            c = dict(kod=kod, tf=tf, sinif=sinif, n_parametre=len(L), n_eslenmeyen=sum(e["kod"] == kod for e in esl), n_varyant=len(V), PF_0=PF0)
            c["param_yok"] = len(L) == 0
            if len(V):
                c["pay_PF_ge_1"] = float((V.PF_v >= 1.0).mean()); c["medyan_PF_v"] = float(V.PF_v.median())
                c["min_PF_v_10"] = float(V[V.carpan.isin([0.9, 1.1])].PF_v.min())
                if not c["pay_PF_ge_1"] >= 0.70: nd.append("P1")
                if not c["medyan_PF_v"] >= 0.85 * PF0: nd.append("P2")
                if not c["min_PF_v_10"] >= 0.90: nd.append("P3")
            if not ver_ok and not c["param_yok"]: nd.append("DOGRULAMA")
            if len(L) and not len(base): nd.append("P4")
            c["gecti"] = not nd; c["neden"] = ";".join(nd); rows_c.append(c)
    pd.concat(rows_v).round(4).to_csv(f"{OUT}/T5_varyant.csv", index=False)
    pd.DataFrame(rows_c).round(4).to_csv(f"{OUT}/T5_config.csv", index=False)
    pd.DataFrame(esl, columns=["kod", "parametre", "deger", "sebep"]).to_csv(f"{OUT}/T5_eslenmeyen.csv", index=False)
    print(pd.DataFrame(rows_c).round(3).to_string()); print(pd.concat(rows_v).round(3).to_string())
if __name__ == "__main__": main()
