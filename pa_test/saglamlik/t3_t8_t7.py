import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from saglamlik.ortak import *
from saglamlik import senaryo

def mar(eq):
    n = len(eq); yil = None
    return eq

def metr(eq, idx):
    yil = (idx[-1] - idx[0]).days / 365.25
    fin = eq[-1]
    cagr = (fin ** (1 / yil) - 1) if (yil > 0 and fin > 0) else (-1.0 if fin <= 0 else 0.0)
    pk = np.maximum.accumulate(eq); dd = float(np.max(1 - eq / pk))
    m = (99.0 if cagr > 0 else 0.0) if dd == 0 else cagr / dd
    return cagr, dd, m, fin - 1

def t3(k):
    K1 = pd.read_csv(f"{OUT}/T1_kombo.csv")
    kombo, cfg = [], []
    for kod, tf, sinif in k.itertuples(index=False):
        T = senaryo.yukle_config("S2", kod, tf, sinif); rows = []
        for s in SEMBOLLER[sinif]:
            df = veri.yukle(s, tf); n = len(df)
            mb = int(K1[(K1.kod == kod) & (K1.sembol == s) & (K1.tf == tf)].max_birim.iloc[0])
            eq = pd.read_parquet(senaryo.yol("eqbar", "S2", kod, s, tf))["eq"].to_numpy()
            t = T[T.sembol == s]
            c = df.c.to_numpy(float)
            cs, ds, ms, ns = metr(eq[250:] / eq[250], df.index[250:])
            eb = c[250:] / c[250]; eb = eb.copy(); eb[-1] *= (1 - 2 * MAL)
            cb, db, mb_, nb = metr(eb, df.index[250:])
            hold = (t.cbar - t.gbar)
            rows.append(dict(kod=kod, sembol=s, tf=tf, CAGR_s=cs, DD_s=ds, MAR_s=ms, CAGR_b=cb, DD_b=db, MAR_b=mb_, net_s=ns, net_b=nb,
                             maruz=hold.sum() / (mb * (n - 250)), uzun_oran=(hold.max() / n if len(t) else 0.0), ntr=len(t)))
        kombo += rows; d = pd.DataFrame(rows)
        r = dict(kod=kod, tf=tf, sinif=sinif, medyan_maruz=d.maruz.median(), medyan_uzun_oran=d.uzun_oran.median())
        r["T3H"] = bool(r["medyan_maruz"] <= 0.90 and r["medyan_uzun_oran"] <= 0.50)
        h = d[d.ntr >= 1]
        r["oran_MAR_ustun"] = float((h.MAR_s >= h.MAR_b).mean()) if len(h) else 0.0
        r["medyan_net_s"] = d.net_s.median(); r["medyan_net_b"] = d.net_b.median()
        r["T3S"] = bool(r["oran_MAR_ustun"] >= 0.50)
        for nm, y in (("long", 1), ("short", -1)):
            q = T[T.yon == y].ret.to_numpy(); r[f"n_{nm}"] = len(q); r[f"PF_{nm}"] = pf(q); r[f"ort_{nm}"] = q.mean() if len(q) else 0.0
        n = len(T)
        r["tek_yon"] = bool((r["n_long"] >= 0.2 * n and r["PF_long"] < 0.9) or (r["n_short"] >= 0.2 * n and r["PF_short"] < 0.9))
        r["neden"] = ";".join(x for x, ok in (("T3H", r["T3H"]),) if not ok)
        cfg.append(r)
    pd.DataFrame(kombo).drop(columns="ntr").round(4).to_csv(f"{OUT}/T3_kombo.csv", index=False)
    C = pd.DataFrame(cfg); C.round(4).to_csv(f"{OUT}/T3_config.csv", index=False); return C

def t8(k):
    rows = []
    for kod, tf, sinif in k.itertuples(index=False):
        T = senaryo.yukle_config("S2", kod, tf, sinif); n = len(T); top = T.ret.sum()
        r = dict(kod=kod, tf=tf, sinif=sinif, n=n, top=top)
        srt = T.ret.sort_values(ascending=False)
        k1 = math.ceil(0.01 * n); k5 = math.ceil(0.05 * n)
        r["top_eksi_%1"] = top - srt.iloc[:k1].sum(); r["top_eksi_%5"] = top - srt.iloc[:k5].sum()
        r["pay_en_iyi_5"] = srt.iloc[:5].sum() / top if top else np.nan
        ts = T.groupby("sembol").ret.sum(); best = ts.idxmax(); r["en_iyi_sembol"] = best
        pos = ts.clip(lower=0).sum(); r["pay_en_iyi_sembol"] = ts.max() / pos if pos > 0 else np.inf
        rest = T[T.sembol != best].ret.to_numpy(); r["top_eksi_en_iyi_sembol"] = rest.sum(); r["PF_eksi_en_iyi_sembol"] = pf(rest)
        T["yil"] = T.t_giris.dt.year; ty = T.groupby("yil").ret.sum(); r["en_iyi_yil"] = int(ty.idxmax())
        posy = ty.clip(lower=0).sum(); r["pay_en_iyi_yil"] = ty.max() / posy if posy > 0 else np.inf
        lim_s = 0.60 if sinif == "emtia" else 0.50; lim_y = 0.75 if (sinif != "kripto" and tf in ("1h", "4h")) else 0.60
        nd = []
        if not r["top_eksi_%1"] > 0: nd.append("K1")
        if not (r["top_eksi_en_iyi_sembol"] > 0 and r["PF_eksi_en_iyi_sembol"] >= 1.0): nd.append("K2")
        if not r["pay_en_iyi_sembol"] <= lim_s: nd.append("K3")
        if not r["pay_en_iyi_yil"] <= lim_y: nd.append("K4")
        r["gecti"] = not nd; r["neden"] = ";".join(nd); rows.append(r)
    C = pd.DataFrame(rows); C.round(4).to_csv(f"{OUT}/T8_config.csv", index=False); return C

def rejim_tablosu(sembol):
    d = veri.yukle(sembol, "1d"); c = d.c
    sma50 = c.rolling(50).mean(); sma200 = c.rolling(200).mean()
    pc = c.shift(1); tr = pd.concat([d.h - d.l, (d.h - pc).abs(), (d.l - pc).abs()], axis=1).max(axis=1)
    atr = tr.copy(); atr.iloc[0] = np.nan
    atr = tr.iloc[1:].ewm(alpha=1 / 14, adjust=False, min_periods=14).mean().reindex(d.index)
    atrp = atr / c; med = atrp.rolling(250).median()
    trend = np.where((c > sma200) & (sma50 > sma200), "BOGA", np.where((c < sma200) & (sma50 < sma200), "AYI", "YATAY"))
    vol = np.where(atrp > med, "YUKSEK", "DUSUK")
    tan = sma200.isna() | med.isna()
    R = pd.DataFrame({"trend": trend, "vol": vol, "tan": tan.values}, index=d.index.floor("D"))
    return R

def t7(k):
    rows = []
    for kod, tf, sinif in k.itertuples(index=False):
        T = senaryo.yukle_config("S2", kod, tf, sinif); parts = []
        for s in SEMBOLLER[sinif]:
            t = T[T.sembol == s].copy(); R = rejim_tablosu(s)
            gun = t.t_giris.dt.floor("D")
            pos = np.searchsorted(R.index.values, gun.values.astype("datetime64[ns]"), side="left") - 1  # gun < D
            ok = pos >= 0; pos = np.where(ok, pos, 0)
            t["trend"] = R.trend.to_numpy()[pos]; t["vol"] = R.vol.to_numpy()[pos]; t["tan"] = R.tan.to_numpy()[pos] | ~ok
            parts.append(t)
        P = pd.concat(parts); tan = P.tan
        r = dict(kod=kod, tf=tf, sinif=sinif, n_tanimsiz=int(tan.sum())); P = P[~tan]
        q = {}
        for nm, col in (("BOGA", "trend"), ("AYI", "trend"), ("YATAY", "trend"), ("YUKSEK", "vol"), ("DUSUK", "vol")):
            x = P[P[col] == nm].ret.to_numpy(); r[f"n_{nm}"] = len(x); r[f"PF_{nm}"] = pf(x); r[f"ort_{nm}"] = x.mean() if len(x) else 0.0
        qual = lambda nm: r[f"n_{nm}"] >= 30
        tr_ = [x for x in ("BOGA", "AYI", "YATAY") if qual(x)]; vo = [x for x in ("YUKSEK", "DUSUK") if qual(x)]
        nd = []
        if any(r[f"PF_{x}"] < 0.80 for x in tr_): nd.append("R1")
        if not (len(tr_) >= 2 and sum(r[f"ort_{x}"] > 0 for x in tr_) >= 2): nd.append("R2")
        if any(r[f"PF_{x}"] < 0.90 for x in vo): nd.append("R3")
        r["gecti"] = not nd; r["neden"] = ";".join(nd); rows.append(r)
    C = pd.DataFrame(rows); C.round(4).to_csv(f"{OUT}/T7_config.csv", index=False); return C

def main():
    k = pd.read_csv(f"{OUT}/T4_config.csv"); k = k[k.gecti][["kod", "tf", "sinif"]]
    c3 = t3(k); print(c3[["kod", "tf", "T3H", "T3S", "medyan_maruz", "medyan_uzun_oran", "oran_MAR_ustun", "tek_yon"]].to_string())
    k8 = c3[c3.T3H][["kod", "tf", "sinif"]]
    c8 = t8(k8); print(c8[["kod", "tf", "gecti", "neden", "pay_en_iyi_sembol", "pay_en_iyi_yil"]].to_string())
    k7 = c8[c8.gecti][["kod", "tf", "sinif"]]
    c7 = t7(k7); print(c7.round(3).to_string())
if __name__ == "__main__": main()
