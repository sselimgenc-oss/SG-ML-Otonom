"""Bar bazli backtest motoru (numba).
Kurallar:
- Sinyal bar t KAPANISINDA degerlendirilir.
- giris_tipi 'kapanis': bar t kapanisinda piyasa emri (fiyat c[t]).
- 'stop'/'limit': bar t kapanisindan sonra bekleyen emir; t+1..t+gecerlilik barlarinda dolarsa girer
  (stop long: h>=seviye, dolum max(o,seviye); limit long: l<=seviye, dolum min(o,seviye); short ayna).
- Stop/hedef bar ici kontrol; ayni barda ikisi de degerse once STOP (muhafazakar). Acilista bosluk -> acilis fiyati.
- Doldugu barda stop kontrol edilir; limit emirle girilen barda hedef sayilmaz (bar ici sira bilinmez, muhafazakar).
- Ters yondeki bekleyen emir dolarken ayni barda acik pozisyonun stopu da degmisse once stop fiyatindan kapanir.
- cik_long/cik_short: bar kapanisinda kapat.
- Ters yon sinyali acik pozisyonu kapatir, sonra yeni yonde acar.
- Ayni yonde tekrar sinyal: pozisyona ekleme, en fazla MAX_BIRIM birim. Her birim, girdigi andaki ozkaynagin 1/MAX_BIRIM'i (bilesik; toplam en fazla ~1x). Ozkaynak 0'a inerse durur.
- Stop/hedef dolum fiyatinin yanlis tarafindaysa (long'da stop>=giris veya hedef<=giris) emir gecersiz sayilir, acilmaz.
- Maliyet: taraf basina komisyon 0.0005 + kayma 0.0005. Varsayilan: fonlama/stop kaymasi yok (stop_kayma=0, fon=None); bkz. TEST_PROTOKOL sec.1.
"""
import numpy as np
from numba import njit

MALIYET = 0.0010  # taraf basina (komisyon + kayma)
MAX_BIRIM = 3

@njit(cache=True)
def _gecerli(side, fp, st, hd):
    if side == 1:
        return (np.isnan(st) or st < fp) and (np.isnan(hd) or hd > fp)
    return (np.isnan(st) or st > fp) and (np.isnan(hd) or hd < fp)

@njit(cache=True)
def _kos(o, h, l, c, L, S, sevL, sevS, stL, stS, hdL, hdS, cxL, cxS, tip, gec, maxb, mal, sk, fon):
    n = len(o)
    yon = np.zeros(maxb, np.int8); gir = np.zeros(maxb); stp = np.zeros(maxb); hdf = np.zeros(maxb)
    ek = np.zeros(maxb); aktif = np.zeros(maxb, np.bool_); nom = np.zeros(maxb); gbar = np.zeros(maxb, np.int64)
    # islem kayitlari
    tr_ret = np.zeros(n * 2); tr_yon = np.zeros(n * 2, np.int8); tr_gbar = np.zeros(n * 2, np.int64); tr_cbar = np.zeros(n * 2, np.int64)
    nt = 0
    eq = np.ones(n); kasa = 1.0
    pL = np.nan; pS = np.nan; pLexp = -1; pS_exp = -1; pLst = np.nan; pLhd = np.nan; pSst = np.nan; pShd = np.nan
    w = 1.0 / maxb
    for t in range(n):
        for k in range(maxb):
            if aktif[k]: ek[k] += yon[k] * fon[t] * o[t] / gir[k]
        # 1) bekleyen emirler
        if tip != 0:
            if t <= pLexp and not np.isnan(pL):
                dol = False; fp = 0.0
                if tip == 1 and h[t] >= pL: dol = True; fp = max(o[t], pL)
                elif tip == 2 and l[t] <= pL: dol = True; fp = min(o[t], pL)
                if dol and not _gecerli(1, fp, pLst, pLhd): dol = False; pL = np.nan
                if dol:
                    for k in range(maxb):
                        if aktif[k] and yon[k] == -1:  # ters yonu kapat
                            cpx = fp; sx = 0.0
                            if not np.isnan(stp[k]) and h[t] >= stp[k]: cpx = max(o[t], stp[k]) if gbar[k] != t else stp[k]; sx = sk
                            r = (gir[k] - cpx) / gir[k] - 2 * mal - ek[k] - sx; kasa += nom[k] * r
                            tr_ret[nt] = r; tr_yon[nt] = -1; tr_gbar[nt] = gbar[k]; tr_cbar[nt] = t; nt += 1; aktif[k] = False
                    for k in range(maxb):
                        if not aktif[k]:
                            aktif[k] = True; ek[k] = sk if tip == 1 else 0.0; nom[k] = w * kasa; yon[k] = 1; gir[k] = fp; stp[k] = pLst; hdf[k] = pLhd; gbar[k] = t; break
                    pL = np.nan
            if t <= pS_exp and not np.isnan(pS):
                dol = False; fp = 0.0
                if tip == 1 and l[t] <= pS: dol = True; fp = min(o[t], pS)
                elif tip == 2 and h[t] >= pS: dol = True; fp = max(o[t], pS)
                if dol and not _gecerli(-1, fp, pSst, pShd): dol = False; pS = np.nan
                if dol:
                    for k in range(maxb):
                        if aktif[k] and yon[k] == 1:
                            cpx = fp; sx = 0.0
                            if not np.isnan(stp[k]) and l[t] <= stp[k]: cpx = min(o[t], stp[k]) if gbar[k] != t else stp[k]; sx = sk
                            r = (cpx - gir[k]) / gir[k] - 2 * mal - ek[k] - sx; kasa += nom[k] * r
                            tr_ret[nt] = r; tr_yon[nt] = 1; tr_gbar[nt] = gbar[k]; tr_cbar[nt] = t; nt += 1; aktif[k] = False
                    for k in range(maxb):
                        if not aktif[k]:
                            aktif[k] = True; ek[k] = sk if tip == 1 else 0.0; nom[k] = w * kasa; yon[k] = -1; gir[k] = fp; stp[k] = pSst; hdf[k] = pShd; gbar[k] = t; break
                    pS = np.nan
        # 2) stop / hedef
        for k in range(maxb):
            if not aktif[k]: continue
            cp = np.nan; r = 0.0; sx = 0.0
            if yon[k] == 1:
                if not np.isnan(stp[k]) and l[t] <= stp[k]: cp = min(o[t], stp[k]) if gbar[k] != t else stp[k]; sx = sk
                elif not np.isnan(hdf[k]) and h[t] >= hdf[k] and not (tip == 2 and gbar[k] == t): cp = max(o[t], hdf[k]) if gbar[k] != t else hdf[k]
                if not np.isnan(cp):
                    r = (cp - gir[k]) / gir[k] - 2 * mal - ek[k] - sx
            else:
                if not np.isnan(stp[k]) and h[t] >= stp[k]: cp = max(o[t], stp[k]) if gbar[k] != t else stp[k]; sx = sk
                elif not np.isnan(hdf[k]) and l[t] <= hdf[k] and not (tip == 2 and gbar[k] == t): cp = min(o[t], hdf[k]) if gbar[k] != t else hdf[k]
                if not np.isnan(cp):
                    r = (gir[k] - cp) / gir[k] - 2 * mal - ek[k] - sx
            if not np.isnan(cp):
                kasa += nom[k] * r; tr_ret[nt] = r; tr_yon[nt] = yon[k]; tr_gbar[nt] = gbar[k]; tr_cbar[nt] = t; nt += 1; aktif[k] = False
        # 3) kapanista cikis sinyalleri
        for k in range(maxb):
            if aktif[k] and ((yon[k] == 1 and cxL[t]) or (yon[k] == -1 and cxS[t])):
                r = ((c[t] - gir[k]) if yon[k] == 1 else (gir[k] - c[t])) / gir[k] - 2 * mal - ek[k]
                kasa += nom[k] * r; tr_ret[nt] = r; tr_yon[nt] = yon[k]; tr_gbar[nt] = gbar[k]; tr_cbar[nt] = t; nt += 1; aktif[k] = False
        # 4) yeni sinyaller
        for side in (1, -1):
            sig = L[t] if side == 1 else S[t]
            if not sig: continue
            if tip == 0:
                if not _gecerli(side, c[t], stL[t] if side == 1 else stS[t], hdL[t] if side == 1 else hdS[t]): continue
                for k in range(maxb):
                    if aktif[k] and yon[k] == -side:
                        r = ((c[t] - gir[k]) if yon[k] == 1 else (gir[k] - c[t])) / gir[k] - 2 * mal - ek[k]
                        kasa += nom[k] * r; tr_ret[nt] = r; tr_yon[nt] = yon[k]; tr_gbar[nt] = gbar[k]; tr_cbar[nt] = t; nt += 1; aktif[k] = False
                for k in range(maxb):
                    if not aktif[k]:
                        aktif[k] = True; ek[k] = 0.0; nom[k] = w * kasa; yon[k] = side; gir[k] = c[t]; gbar[k] = t
                        stp[k] = stL[t] if side == 1 else stS[t]; hdf[k] = hdL[t] if side == 1 else hdS[t]
                        break
            else:
                if side == 1 and not np.isnan(sevL[t]):
                    pL = sevL[t]; pLexp = t + gec; pLst = stL[t]; pLhd = hdL[t]
                elif side == -1 and not np.isnan(sevS[t]):
                    pS = sevS[t]; pS_exp = t + gec; pSst = stS[t]; pShd = hdS[t]
        # 5) piyasa degerli ozkaynak
        ac = 0.0
        for k in range(maxb):
            if aktif[k]:
                ac += nom[k] * (((c[t] - gir[k]) if yon[k] == 1 else (gir[k] - c[t])) / gir[k] - mal - ek[k])
        eq[t] = kasa + ac
        if eq[t] <= 0.0:
            eq[t:] = 0.0; kasa = 0.0
            for k in range(maxb): aktif[k] = False
            break
    # sonda acik kalanlari kapat
    for k in range(maxb):
        if aktif[k]:
            r = ((c[n - 1] - gir[k]) if yon[k] == 1 else (gir[k] - c[n - 1])) / gir[k] - 2 * mal - ek[k]
            kasa += nom[k] * r; tr_ret[nt] = r; tr_yon[nt] = yon[k]; tr_gbar[nt] = gbar[k]; tr_cbar[nt] = n - 1; nt += 1
    if kasa > 0.0: eq[n - 1] = kasa
    return eq, tr_ret[:nt], tr_yon[:nt], tr_gbar[:nt], tr_cbar[:nt]

TIP = {"kapanis": 0, "stop": 1, "limit": 2}

ISINMA = 250  # ilk 250 bar gosterge isinmasi: giris yok (tum stratejiler icin ayni)

def kos(df, sig, giris_tipi="kapanis", gecerlilik=1, max_birim=MAX_BIRIM, maliyet=MALIYET, isinma=ISINMA, stop_kayma=0.0, fon=None):
    sig = sig.copy(); sig.iloc[:isinma, sig.columns.get_indexer(["long", "short"])] = False
    f = lambda k: sig[k].to_numpy(dtype=float)
    b = lambda k: sig[k].fillna(False).to_numpy(dtype=bool)
    return _kos(df.o.to_numpy(float), df.h.to_numpy(float), df.l.to_numpy(float), df.c.to_numpy(float),
                b("long"), b("short"), f("seviye_long"), f("seviye_short"), f("stop_long"), f("stop_short"),
                f("hedef_long"), f("hedef_short"), b("cik_long"), b("cik_short"), TIP[giris_tipi], int(gecerlilik), int(max_birim), maliyet, float(stop_kayma),
                np.zeros(len(df)) if fon is None else np.ascontiguousarray(fon, dtype=np.float64))

def ozet(df, eq, ret, yon):
    n = len(ret); yil = (df.index[-1] - df.index[0]).days / 365.25
    kaz = ret[ret > 0].sum(); kay = -ret[ret < 0].sum()
    tepe = np.maximum.accumulate(eq); dd = float(((eq - tepe) / tepe).min()) if len(eq) else 0.0
    son = float(eq[-1]) if len(eq) else 1.0
    return {"islem": n, "kazanma_%": round(100 * (ret > 0).mean(), 1) if n else 0.0,
            "kar_faktoru": round(kaz / kay, 2) if kay > 0 else (float("inf") if kaz > 0 else 0.0),
            "ort_islem_%": round(100 * ret.mean(), 3) if n else 0.0,
            "net_getiri_%": round(100 * (son - 1), 1),
            "yillik_%": round(100 * (max(son, 1e-9) ** (1 / yil) - 1), 1) if yil > 0 else 0.0,
            "max_dd_%": round(100 * dd, 1), "long": int((yon == 1).sum()), "short": int((yon == -1).sum())}
