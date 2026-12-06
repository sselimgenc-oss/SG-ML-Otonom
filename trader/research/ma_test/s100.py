"""periyotlu_100.json içindeki S001–S100 giriş stratejilerini test eder.

Kullanılan veri, maliyet, iç/dış ayrımı ve motor: calistir.py / motor.py (önceki testle aynı).
Her S-kodunun periyotu AYNEN kullanılır (parse_per). Tetik ailesi `tetik` alanından, ek koşullar
`ek_kosul` tokenlarından, çıkış `cikis` kodundan alınır (ETIKET_KODLARI.md). Uygulanamayan
tokenlar ve tamamen test edilemeyen stratejiler raporda işaretlenir.

Çalıştırma: python3 s100.py  -> sonuc_100.csv, SONUC_100.md
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from calistir import MIN_N, PERIODS, SERIES, fmt, load
from motor import buy_hold, simulate
from strateji import Sinyal, _finalize, atr, ema, macd_hist, rsi, sma

HERE = Path(__file__).resolve().parent

# Kartta sayısal veya veri olarak test edilemeyen stratejiler (gerekçe ile)
NOT_TESTABLE = {
    "S053": "ORB (açılış aralığı) dakikalık/gün içi veri gerekiyor",
    "S058": "gap eşiği ve MA5 uzaklık eşiği kartta sayısal değil; gün içi tetik yok",
    "S063": "VIX verisi yok (indirilmedi)",
    "S072": "açılışın ilk yarım saatindeki uç noktalar (dakikalık veri) gerekiyor",
    "S088": "UTC saat penceresi kartta sayısal değil (Londra yakalama); 1d/4s'de hizalanamıyor",
    "S089": "açılış gap + VWAP + 1m-5m gün içi veri gerekiyor",
    "S098": "kartta uygulanabilir kural yok (\"uzun süreli düşüş trendi\" tanımsız)",
}

# ek_kosul tokenlarından hangileri tetik (osilatör/mum) olarak tüketilir
OS_TOKENS = {"RSI2", "STO", "STORSI", "MACD", "CCI", "WR", "%B", "RSI-EMA", "OSC", "RSI"}
MUM_TOKENS = {"ENG", "PIN", "CEKIC", "IB", "BABY", "MUM"}


# ---------- periyot ayrıştırma (kartta yazan AYNEN) ----------

def parse_per(p: str) -> list[int]:
    """'20/40'->[20,40], '3-5/13-21'->[3,5,13,21], '?'->[], '?/200'->[20,200], '10AY'->[210]."""
    p = (p or "?").replace(" ", "")
    if p in ("?", ""):
        return []
    if "AY" in p:  # aylık: 1 ay ~ 21 işlem günü
        return [int(re.search(r"\d+", p).group()) * 21]
    out: list[int] = []
    for part in p.split("/"):
        if part == "?":
            out.append(20)  # kartta yok: hızlı MA varsayımı (README)
            continue
        for m in re.finditer(r"(?:SMA|EMA|WMA|LWMA|HMA|SMMA)?(\d+)(?:-(\d+))?", part):
            out.append(int(m.group(1)))
            if m.group(2):
                out.append(int(m.group(2)))
    return out


# ---------- göstergeler (bir kez hesaplanır) ----------

class Ind:
    def __init__(self, df: pd.DataFrame):
        o, h, l, c = df["open"], df["high"], df["low"], df["close"]
        self.o, self.h, self.l, self.c = o, h, l, c
        self._ma: dict = {}
        self.atr14 = atr(h, l, c, 14)
        self.rsi14, self.rsi2 = rsi(c, 14), rsi(c, 2)
        self.macdh = macd_hist(c)
        ll5, hh5 = l.rolling(5).min(), h.rolling(5).max()
        raw = 100 * (c - ll5) / (hh5 - ll5)
        self.k = raw.rolling(3).mean()
        tp = (h + l + c) / 3
        smtp = tp.rolling(20).mean()
        md = (tp - smtp).abs().rolling(20).mean()
        self.cci = (tp - smtp) / (0.015 * md)
        hh14, ll14 = h.rolling(14).max(), l.rolling(14).min()
        self.wr = -100 * (hh14 - c) / (hh14 - ll14)
        self.sma20 = sma(c, 20)
        sd20 = c.rolling(20).std(ddof=0)
        self.bb_up, self.bb_lo = self.sma20 + 2 * sd20, self.sma20 - 2 * sd20
        self.pctb = (c - self.bb_lo) / (self.bb_up - self.bb_lo)
        # ADX(14)
        up, dn = h.diff(), -l.diff()
        pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=c.index)
        mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=c.index)
        pc = c.shift(1)
        trr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
        pdi = 100 * pdm.ewm(alpha=1 / 14, adjust=False).mean() / trr.ewm(alpha=1 / 14, adjust=False).mean()
        mdi = 100 * mdm.ewm(alpha=1 / 14, adjust=False).mean() / trr.ewm(alpha=1 / 14, adjust=False).mean()
        self.adx = (100 * (pdi - mdi).abs() / (pdi + mdi)).ewm(alpha=1 / 14, adjust=False).mean()
        # Heikin-Ashi rengi
        hc = ((o + h + l + c) / 4).to_numpy()
        ho = np.empty(len(c)); ho[0] = (o.iloc[0] + c.iloc[0]) / 2
        for i in range(1, len(c)):
            ho[i] = (ho[i - 1] + hc[i - 1]) / 2
        self.ha_color = pd.Series(np.sign(hc - ho), index=c.index)

    def ma(self, n: int, src: str = "close") -> pd.Series:
        k = (int(n), src)
        if k not in self._ma:
            s = {"close": self.c, "high": self.h, "low": self.l}[src]
            self._ma[k] = ema(s, int(n))  # SMA/EMA ayrımı yok sayılır (ETIKET_KODLARI.md)
        return self._ma[k]


def _f(x) -> pd.Series:
    return x.fillna(False).astype(bool)


def cross_up(a, b):  # sabit eşik de kabul eder (osilatör 10/20/80 gibi)
    return _cross(a, b, up=True)


def cross_dn(a, b):
    return _cross(a, b, up=False)


def _cross(a, b, up: bool):
    if not isinstance(b, pd.Series):
        b = pd.Series(float(b), index=a.index)
    if up:
        return _f((a > b) & (a.shift(1) <= b.shift(1)))
    return _f((a < b) & (a.shift(1) >= b.shift(1)))


def _align(I: Ind, periods: list[int], up: bool) -> pd.Series:
    ms = [I.ma(n) for n in periods]
    cond = pd.Series(True, index=I.c.index)
    for a, b_ in zip(ms[:-1], ms[1:]):
        cond &= (a > b_) if up else (a < b_)
    return _f(cond)


# ---------- tetik ailesi ----------

def trigger(tet: str, toks: list[str], P: list[int], I: Ind, notes: list[str]):
    c, h, l, o = I.c, I.h, I.l, I.o
    idx = c.index
    p0 = P[0] if P else 20
    p1 = P[1] if len(P) > 1 else 50
    pl = P[-1] if P else 200
    gate_l = pd.Series(True, index=idx)
    gate_s = pd.Series(True, index=idx)

    if tet == "KS":
        f, s = I.ma(p0), I.ma(p1)
        up, dn = cross_up(f, s), cross_dn(f, s)
        notes.append(f"EMA{p0}/EMA{p1} kesişimi")
    elif tet == "FK":
        m = I.ma(p0)
        up, dn = cross_up(c, m), cross_dn(c, m)
        notes.append(f"fiyat EMA{p0}'yı kesiyor")
    elif tet == "KR":
        if "PIVOT" in toks:
            ph = (h == h.rolling(5, center=True).max()).shift(2).fillna(False).astype(bool)
            pl_ = (l == l.rolling(5, center=True).min()).shift(2).fillna(False).astype(bool)
            lh = h.shift(2).where(ph).ffill()
            ll = l.shift(2).where(pl_).ffill()
            m = I.ma(p0)
            up, dn = cross_up(c, lh) & (c > m), cross_dn(c, ll) & (c < m)
            notes.append(f"pivot kırılımı, EMA{p0} tarafı")
        else:
            m = I.ma(p0)
            up, dn = cross_up(c, m), cross_dn(c, m)
            notes.append(f"KR MA kırılımı = fiyat EMA{p0} kesişimi (FK ile aynı tanım)")
    elif tet == "GC":
        m = I.ma(p0)
        if len(P) >= 2:
            tu, td = m > I.ma(pl), m < I.ma(pl)
            notes.append(f"trend EMA{p0} vs EMA{pl}")
        else:
            tu, td = m > m.shift(5), m < m.shift(5)
            notes.append("trend: EMA eğimi (kartta trend tanımı yok)")
        up = tu & (l <= m) & (c > m) & (c > o)
        dn = td & (h >= m) & (c < m) & (c < o)
        notes.append("geri çekilme + boğa/ayı kapanış")
    elif tet == "ZB":
        if "BB" in toks:
            up, dn = cross_up(c, I.bb_up), cross_dn(c, I.bb_lo)
            notes.append("Bollinger bant kapanış kırılımı")
        else:
            up, dn = cross_up(c, I.ma(p0, "high")), cross_dn(c, I.ma(p0, "low"))
            notes.append(f"EMA{p0}(High/Low) zarfı kapanış kırılımı")
    elif tet == "OD":
        m = I.ma(p0)
        if "ATR" in toks:
            a = I.atr14
            up = ((m - c) >= 2 * a) & (c > c.shift(1))
            dn = ((c - m) >= 2 * a) & (c < c.shift(1))
            notes.append(f"EMA{p0}'dan 2 ATR sapma + dönüş (2 ATR eşiği varsayımı)")
        else:
            sd = c.rolling(p0).std(ddof=0)
            lo, hi = m - 2 * sd, m + 2 * sd
            up = (c.shift(1) < lo.shift(1)) & (c >= lo)
            dn = (c.shift(1) > hi.shift(1)) & (c <= hi)
            notes.append(f"EMA{p0} ±2 SD bant dönüşü")
    elif tet == "DZ":
        ps = P if len(P) >= 2 else [p0, p1]
        up = _align(I, ps, True) & ~_align(I, ps, True).shift(1).fillna(False).astype(bool)
        dn = _align(I, ps, False) & ~_align(I, ps, False).shift(1).fillna(False).astype(bool)
        notes.append(f"MA dizilimi oluşumu {ps}")
    elif tet == "SK":
        bw = (I.bb_up - I.bb_lo) / I.sma20
        N = p0 if P else 20
        sq = bw <= bw.rolling(N).quantile(0.2)
        recent = _f(sq.rolling(5).max())
        up = cross_up(c, I.sma20) & recent
        dn = cross_dn(c, I.sma20) & recent
        notes.append(f"bant genişliği son {N} barın %20'si, SMA20 kırılımı")
    elif tet == "OS":
        if "RSI2" in toks:
            x = I.rsi2; up, dn = cross_up(x, 10), cross_dn(x, 90); notes.append("RSI(2) 10/90 eşik")
        elif any(t in toks for t in ("STO", "STORSI", "OSC")):
            x = I.k; up, dn = cross_up(x, 20), cross_dn(x, 80); notes.append("stokastik(5,3,3) 20/80 eşik")
        elif "MACD" in toks:
            x = I.macdh; up, dn = cross_up(x, 0), cross_dn(x, 0); notes.append("MACD histogram sıfır geçişi")
        elif "CCI" in toks:
            x = I.cci; up, dn = cross_up(x, -100), cross_dn(x, 100); notes.append("CCI(20) ±100 eşik")
        elif "WR" in toks:
            x = I.wr; up, dn = cross_up(x, -80), cross_dn(x, -20); notes.append("Williams %R -80/-20")
        elif "%B" in toks:
            x = I.pctb; up, dn = cross_up(x, 0), cross_dn(x, 1); notes.append("%B 0/1 eşik")
        elif "RSI-EMA" in toks:
            x = I.rsi14; m = ema(x, p0 if P else 21)
            up, dn = cross_up(x, m), cross_dn(x, m); notes.append("RSI(14) / EMA(RSI) çaprazı")
        else:
            x = I.rsi14; up, dn = cross_up(x, 30), cross_dn(x, 70)
            notes.append("RSI(14) 30/70 eşik (eşik kartta açık değil: varsayım)")
        if P:
            gate_l = c > I.ma(pl); gate_s = c < I.ma(pl)
            notes.append(f"MA koşulu: fiyat EMA{pl} tarafı")
        up, dn = _f(up), _f(dn)
    elif tet == "MUM":
        eng_u = (c > o) & (c.shift(1) < o.shift(1)) & (c >= o.shift(1)) & (o <= c.shift(1))
        eng_d = (c < o) & (c.shift(1) > o.shift(1)) & (c <= o.shift(1)) & (o >= c.shift(1))
        body = (c - o).abs()
        lw = np.minimum(o, c) - l
        uw = h - np.maximum(o, c)
        pin_u = (lw >= 2 * body) & (body > 0)
        pin_d = (uw >= 2 * body) & (body > 0)
        inside = (h < h.shift(1)) & (l > l.shift(1))
        ib_u = inside.shift(1).fillna(False).astype(bool) & (c > h.shift(1))
        ib_d = inside.shift(1).fillna(False).astype(bool) & (c < l.shift(1))
        rng = h - l
        doji = (body <= 0.1 * rng).shift(1).fillna(False).astype(bool)
        baby_u = doji & (h.shift(1) < l.shift(2)) & (l > h.shift(1))
        baby_d = doji & (l.shift(1) > h.shift(2)) & (h < l.shift(1))
        if "ENG" in toks:
            up, dn = eng_u, eng_d; notes.append("yutan mum")
        elif "PIN" in toks or "CEKIC" in toks:
            up, dn = pin_u, pin_d; notes.append("pin bar / çekiç")
        elif "IB" in toks:
            up, dn = ib_u, ib_d; notes.append("inside bar kırılımı")
        elif "BABY" in toks:
            up, dn = baby_u, baby_d; notes.append("terk edilmiş bebek (1d gap yaklaşımı)")
        else:
            up, dn = eng_u | pin_u, eng_d | pin_d; notes.append("yutan veya pin mum")
        if P:
            gate_l = c > I.ma(p0); gate_s = c < I.ma(p0)
            notes.append(f"MA koşulu: fiyat EMA{p0} tarafı")
        up, dn = _f(up), _f(dn)
    else:
        raise ValueError(f"bilinmeyen tetik {tet}")
    return _f(up), _f(dn), _f(gate_l), _f(gate_s)


# ---------- ek koşul filtreleri ----------

def filters(toks: list[str], tet: str, P: list[int], I: Ind, notes: list[str]):
    idx = I.c.index
    al = pd.Series(True, index=idx)
    as_ = pd.Series(True, index=idx)
    c = I.c
    p0 = P[0] if P else 20
    p1 = P[1] if len(P) > 1 else 50
    pl = P[-1] if P else 200
    consumed = set()
    if tet == "OS":
        consumed |= OS_TOKENS
    if tet == "MUM":
        consumed |= MUM_TOKENS
    for t in toks:
        if t in consumed or t in ("", "-"):
            continue
        if t == "HHHL":
            al &= I.ma(p0) > I.ma(p1); as_ &= I.ma(p0) < I.ma(p1)
        elif t == "EGIM":
            m = I.ma(p0); al &= m > m.shift(5); as_ &= m < m.shift(5)
        elif t == "HTF":
            m = I.ma(200); al &= c > m; as_ &= c < m
        elif t == "FTARAF":
            m = I.ma(pl); al &= c > m; as_ &= c < m
            notes.append("FTARAF: fiyat uzun MA tarafı (kartta açık değil: varsayım)")
        elif t == "RSI":
            al &= I.rsi14 > 50; as_ &= I.rsi14 < 50
        elif t == "STO":
            al &= I.k < 80; as_ &= I.k > 20
        elif t == "MACD":
            al &= I.macdh > 0; as_ &= I.macdh < 0
        elif t == "CCI":
            al &= I.cci > 0; as_ &= I.cci < 0
        elif t == "ADX":
            al &= I.adx > 20; as_ &= I.adx > 20
        elif t == "ATR":
            vol_up = I.atr14 > I.atr14.rolling(20).mean()
            al &= vol_up; as_ &= vol_up
        elif t == "BB":
            al &= c > I.sma20; as_ &= c < I.sma20
        elif t == "HA":
            al &= I.ha_color > 0; as_ &= I.ha_color < 0
        elif t == "DZ":
            ps = P if len(P) >= 2 else [p0, p1]
            al &= _align(I, ps, True); as_ &= _align(I, ps, False)
        else:
            notes.append(f"ek token uygulanmadı: {t}")
    return _f(al), _f(as_)


# ---------- çıkış ----------

def exits(cikis: str, P: list[int], I: Ind, notes: list[str]):
    c = I.c
    p0 = P[0] if P else 20
    never = pd.Series(False, index=c.index)
    if cikis == "FK":
        m = I.ma(p0)
        return "trail", c < m, c > m
    if cikis == "IZ":
        m = I.ma(p0)
        notes.append(f"iz süren çıkış: EMA{p0}")
        return "trail", c < m, c > m
    if cikis == "OR":
        m = I.sma20
        notes.append("ortalamaya dönüşte çıkış: SMA20")
        return "trail", c >= m, c <= m
    if cikis == "OS":
        x = I.rsi14
        notes.append("osilatör eşiğinde çıkış: RSI(14) 70/30 (varsayım)")
        return "trail", x > 70, x < 30
    if cikis == "EGIM":
        m = I.ma(p0)
        return "trail", m < m.shift(1), m > m.shift(1)
    # TS, KS, SH, Y: ters sinyal (flip); SH'nin kartta sayısal stop/hedefi yok -> ortak kural (2 ATR)
    if cikis == "SH":
        notes.append("kartta sabit stop/hedef sayısal değil; ortak kural (2 ATR, ters sinyal)")
    if cikis == "Y":
        notes.append("çıkış kartta yok: ters sinyal + 2 ATR stop")
    return "flip", never, never


# ---------- strateji kurulumu ----------

def build(s: dict, I: Ind):
    tet = s["tetik"]
    toks = [t for t in (s.get("ek_kosul") or "").split("+") if t and t != "-"]
    P = parse_per(s.get("periyot", "?"))
    notes: list[str] = []
    up, dn, gl, gs = trigger(tet, toks, P, I, notes)
    al, as_ = filters(toks, tet, P, I, notes)
    mode, tux, tdx = exits(s["cikis"], P, I, notes)
    sig = Sinyal(ev_up=up, ev_dn=dn,
                 allow_long=_f(al & gl), allow_short=_f(as_ & gs),
                 trail_up_exit=_f(tux), trail_dn_exit=_f(tdx),
                 mode=mode, atr=I.atr14)
    sig = _finalize(sig, I.c.index)
    if sig.atr is None:
        sig.atr = I.atr14
    return sig, P, notes


def main() -> None:
    cards = json.loads((HERE / "periyotlu_100.json").read_text(encoding="utf-8"))
    cache = {}
    rows, meta = [], []
    for ad_label, ad, inst, cost in SERIES:
        df = load(ad)
        cache[ad] = (df, Ind(df) if df is not None else None, inst, cost, ad_label)

    for s in cards:
        no = s["no"]
        short = f"{s['tetik']} + {s.get('ek_kosul') or '-'} · {s['yon']} · çıkış {s['cikis']} · periyot {s['periyot']}"
        if no in NOT_TESTABLE:
            meta.append({"no": no, "kisa": short, "periyot": s["periyot"], "durum": "test edilemedi",
                         "neden": NOT_TESTABLE[no], "not": ""})
            continue
        try:
            built = {}
            for ad_label, ad, inst, cost in SERIES:
                df, I, _, _, _ = cache[ad]
                if df is None:
                    continue
                sig, P, notes = build(s, I)
                built[ad] = (sig, P, notes)
        except Exception as e:  # kural uygulanamadı: açık işaret, sessiz atlama yok
            meta.append({"no": no, "kisa": short, "periyot": s["periyot"], "durum": "test edilemedi",
                         "neden": f"uygulama hatası: {e}", "not": ""})
            continue
        ref_notes = next(iter(built.values()))[2] if built else []
        meta.append({"no": no, "kisa": short, "periyot": s["periyot"], "durum": "test edildi",
                     "neden": "", "not": "; ".join(dict.fromkeys(ref_notes))})
        for ad_label, ad, inst, cost in SERIES:
            if ad not in built:
                continue
            df, I, _, _, _ = cache[ad]
            sig = built[ad][0]
            o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
            idx = df.index
            for pname, (ps, pe) in PERIODS.items():
                i0 = int(idx.searchsorted(ps))
                i1 = int(idx.searchsorted(pe, side="right"))
                r = simulate(o, h, l, c, sig, cost, i0, i1)
                rows.append({"no": no, "kisa": short, "instrument": inst, "seri": ad_label, "donem": pname,
                             "n": r.n, "win": r.win, "pf": r.pf, "ret": r.ret, "mdd": r.mdd,
                             "bh_ret": buy_hold(o, c, cost, i0, i1)[0], "bh_mdd": buy_hold(o, c, cost, i0, i1)[1],
                             "yetersiz": r.n < MIN_N})
        print("tamam:", no)

    out = pd.DataFrame(rows)
    out.to_csv(HERE / "sonuc_100.csv", index=False)
    write_md(out, meta)
    print("yazıldı: sonuc_100.csv, SONUC_100.md")


def write_md(out: pd.DataFrame, meta: list[dict]) -> None:
    L = ["# S001–S100 MA stratejileri: geri test sonuçları\n",
         "Kaynak: `periyotlu_100.json` (periyotlar AYNEN), `ETIKET_KODLARI.md`. Veri, maliyet, iç (2020–2023) / dış (2024–veri sonu) ayrımı ve motor önceki testle aynı (`SONUC.md`). Üretim: `s100.py`.\n",
         "Veri: BTC/ETH Binance 1d+4h; XAU GC=F, Brent BZ=F, SPX ^GSPC 1d. Kart 1m/5m/15m ise 1d/4s'de koşuldu. Maliyet: kripto 0,07%, diğerleri 0,03% taraf başına. Stop 2 ATR(14); çıkış kodu uygulaması aşağıda. Hiçbir parametre optimize edilmedi.\n"]

    # özet (betik çıktısı)
    L.append("## Özet: dış örneklemde PF > 1,2 ve ≥30 işlem olan enstrüman sayısı\n")
    dis = out[out.donem.str.startswith("Dış")] if len(out) else out
    rank = []
    for no, g in dis.groupby("no", sort=False):
        inst_ok = sorted({inst for inst, gi in g.groupby("instrument") if ((gi.pf > 1.2) & (~gi.yetersiz) & (gi.pf != float("inf"))).any()})
        rank.append((no, len(inst_ok), ", ".join(inst_ok), g.kisa.iloc[0]))
    rank.sort(key=lambda x: (-x[1], x[0]))
    L.append("| No | Enstrüman sayısı | Enstrümanlar | Strateji |\n|---|---|---|---|")
    for no, k, names, kisa in rank:
        L.append(f"| {no} | {k} | {names or '-'} | {kisa} |")
    L.append("")
    tested = [m for m in meta if m["durum"] == "test edilemedi"]
    L.append("## Test edilemeyenler ve nedenleri\n")
    L.append("| No | Strateji | Neden |\n|---|---|---|")
    for m in tested:
        L.append(f"| {m['no']} | {m['kisa']} | {m['neden']} |")
    L.append("")

    # strateji tanımları ve uygulama notları
    L.append("## Strateji tanımları ve uygulama notları\n")
    L.append("| No | Strateji | Periyot | Durum | Uygulama notu |\n|---|---|---|---|---|")
    for m in meta:
        note = m["not"] if m["durum"] == "test edildi" else m["neden"]
        L.append(f"| {m['no']} | {m['kisa']} | {m['periyot']} | {m['durum']} | {note} |")
    L.append("")

    # sonuç tablosu
    L.append("## Tüm sonuçlar (strateji × seri × dönem)\n")
    L.append("| No | Seri | Dönem | İşlem | Kazanma | PF | Toplam getiri | Maks. düşüş | Al-ve-tut getiri | Not |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for _, r in out.iterrows():
        pf = "∞" if (isinstance(r.pf, float) and np.isinf(r.pf)) else ("-" if pd.isna(r.pf) else f"{r.pf:.2f}")
        L.append(f"| {r.no} | {r.seri} | {r.donem.split(' ')[0]} | {int(r.n)} | {fmt(r.win, d=1)} | {pf} | {fmt(r.ret)} | {fmt(r.mdd)} | {fmt(r.bh_ret)} | {'yetersiz örnek' if r.yetersiz else ''} |")
    L.append("")
    (HERE / "SONUC_100.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
