"""Paper (ileri) test koşucusu — GitHub Actions'ta 4 saatte bir çalışır (.github/workflows/paper.yml).

Ne yapar:
  1. Güncel veriyi indirir (BTC 1d/4h, ETH 4h: Binance data-api; Brent BZ=F: Yahoo). Tamamlanmamış son bar atılır.
  2. Adil testin aday listesindeki stratejileri (adil_test/cikti/adaylar.csv; kod ve motor AYNEN kitap_test/ ve ma_test/)
     tüm geçmişle hesaplar, motoru yalnız paper başlangıcından (ayar.json) bugüne koşar.
     Stratejiler nedensel (adil testte K1 denetimi) olduğundan her koşuda baştan hesaplamak artımlı paper ile aynıdır.
  3. --cikti klasörüne yazar: durum.csv (strateji başına özet + açık pozisyon), islemler.csv (bütün paper işlemleri),
     gecmis.csv (her koşuda bir satır/strateji, eklenir), PAPER.md (okunur özet).
Hiçbir sayı elle yazılmaz; veri alınamazsa o seri "veri alınamadı" diye raporlanır, sahte veri üretilmez.

Kullanım:  python3 paper.py --cikti <klasör>
"""
from __future__ import annotations
import argparse, glob, importlib.util, json, os, subprocess, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
R = HERE.parent
KITAP, MA = R / "kitap_test", R / "ma_test"
ADAY = R / "adil_test" / "cikti" / "adaylar.csv"
AYAR = json.loads((HERE / "ayar.json").read_text(encoding="utf-8"))
BAS = pd.Timestamp(os.environ.get("PAPER_BASLANGIC", AYAR["baslangic"]), tz="UTC")   # ortam değişkeni yalnız sınama için
MALIYET = {"BTC": 0.0007, "ETH": 0.0007, "BRENT": 0.0003}          # testlerle aynı (taraf başına)
SERI = {"BTC_1d": ("binance", "BTCUSDT", "1d"), "BTC_4h": ("binance", "BTCUSDT", "4h"),
        "ETH_4h": ("binance", "ETHUSDT", "4h"), "BRENT_1d": ("yahoo", "BZ=F", "1d")}
SURE = {"1d": pd.Timedelta(days=1), "4h": pd.Timedelta(hours=4)}


# ------------------------------------------------------------------ veri
def veri_indir(klasor: Path) -> dict:
    sys.path.insert(0, str(KITAP))
    import veri as kv                                             # kitap_test/veri.py: binance(), yahoo()
    simdi = pd.Timestamp.now(tz="UTC"); bilgi = {}
    for ad, (kaynak, sym, tf) in SERI.items():
        df, hata = None, None
        for k in range(4):
            try:
                df = kv.binance(sym, tf) if kaynak == "binance" else kv.yahoo(sym); break
            except Exception as e:
                hata = repr(e)[:200]; time.sleep(5 * (k + 1))
        if df is None:
            bilgi[ad] = {"durum": "veri alınamadı", "hata": hata}; continue
        if kaynak == "binance":
            df = df[df.index + SURE[tf] <= simdi]                  # kapanmamış bar atılır
        else:
            df = df[df.index.normalize() < simdi.normalize()]      # günlük: bugünün (bitmemiş) barı atılır
        df = df[~df.index.duplicated()].sort_index()
        df.index.name = "t"; df.to_csv(klasor / f"{ad}.csv")
        bilgi[ad] = {"durum": "tamam", "kaynak": f"{kaynak} {sym}", "son_bar": str(df.index[-1]), "bar": len(df)}
    return bilgi


def _yukle(klasor: Path, ad: str) -> pd.DataFrame:
    return pd.read_csv(klasor / f"{ad}.csv", index_col=0, parse_dates=True)


def _islem_satirlari(kayit, idx, kume, sid, seri):
    return [{"kume": kume, "id": sid, "seri": seri, "giris": str(idx[gi]), "cikis": str(idx[ci]),
             "yon": int(yon), "getiri": float(r), "acik": tip == "K"} for gi, ci, tip, yon, r in kayit]


# ------------------------------------------------------------------ aileler (motor.py adları çakıştığı için ayrı süreç)
def aile_kitap(klasor: Path, satirlar: list) -> dict:
    os.chdir(KITAP); sys.path.insert(0, str(KITAP))
    from motor import kos
    fonk = {}
    for yol in sorted(glob.glob("stratejiler/[ab][0-9]*.py")):
        spec = importlib.util.spec_from_file_location(Path(yol).stem, yol); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        fonk.update(m.STRATEJILER)
    ozet, islem = [], []
    for a in satirlar:
        df = _yukle(klasor, a["seri"]); kay = []
        r = kos(df, fonk[a["id"]](df.copy()), MALIYET[a["seri"].split("_")[0]], BAS.tz_localize(None), "2100-01-01", kayit=kay)
        ozet.append({**a, **{k: r[k] for k in ("n", "pf", "getiri", "maks_dusus", "acik_yon", "acik_giris", "acik_stop")},
                     "son_bar": str(df.index[-1]), "son_kapanis": float(df.close.iloc[-1])})
        islem += _islem_satirlari(kay, df.index, a["kume"], a["id"], a["seri"])
    return {"ozet": ozet, "islem": islem}


def aile_ma(klasor: Path, satirlar: list) -> dict:
    os.chdir(MA); sys.path.insert(0, str(MA))
    from motor import simulate
    from strateji import build_all
    import s100
    kartlar = {k["no"]: k for k in json.loads((MA / "periyotlu_100.json").read_text(encoding="utf-8"))}
    ozet, islem = [], []
    for a in satirlar:
        df = _yukle(klasor, a["seri"]); df.index = df.index.tz_localize(None)     # ma_test tz'siz dizin kullanır
        df = df[["open", "high", "low", "close"]].astype(float)
        sig = build_all(df)[a["id"]] if a["kume"] == "MA_G" else s100.build(kartlar[a["id"]], s100.Ind(df))[0]
        o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
        i0 = int(df.index.searchsorted(BAS.tz_localize(None))); kay = []
        if i0 >= len(df):
            r = None
        else:
            r = simulate(o, h, l, c, sig, MALIYET[a["seri"].split("_")[0]], i0, len(df), kayit=kay)
        ozet.append({**a, "n": r.n if r else 0, "pf": r.pf if r else np.nan, "getiri": r.ret if r else 0.0,
                     "maks_dusus": r.mdd if r else 0.0, "acik_yon": r.acik_yon if r else 0,
                     "acik_giris": r.acik_giris if r else np.nan, "acik_stop": r.acik_stop if r else np.nan,
                     "son_bar": str(df.index[-1]), "son_kapanis": float(c[-1])})
        islem += _islem_satirlari(kay, df.index.tz_localize("UTC"), a["kume"], a["id"], a["seri"])
    return {"ozet": ozet, "islem": islem}


# ------------------------------------------------------------------ rapor
def _y(x, pct=True):
    if x is None or (isinstance(x, float) and np.isnan(x)): return "-"
    if isinstance(x, float) and np.isinf(x): return "∞"
    return f"{x * 100:.2f}%" if pct else f"{x:.2f}"


def rapor(cikti: Path, D: pd.DataFrame, I: pd.DataFrame, bilgi: dict, zaman: str):
    yon = {1: "LONG", -1: "SHORT", 0: "yok"}
    L = [f"# Paper test durumu (betik çıktısı: paper.py)", "",
         f"Son koşu: {zaman} UTC · Paper başlangıcı: {BAS.date()} · Stratejiler: adil testin aday listesi "
         f"({D.grup.nunique()} tekil strateji, {len(D)} kart).", "",
         "Kanıtlanmış değil: adil testte çoklu test düzeltmesini geçemediler; rastgeleden iyi oldukları için izleniyorlar.",
         "Getiri: paper başlangıcından bugüne, maliyet dahil, açık pozisyon son kapanıştan değerlenmiş. Kaldıraç yok.", "",
         "## Veri", "", "| seri | durum | kaynak | son kapanmış bar | bar |", "|---|---|---|---|---|"]
    for ad, b in bilgi.items():
        L.append(f"| {ad} | {b['durum']} | {b.get('kaynak', b.get('hata', ''))} | {b.get('son_bar', '-')} | {b.get('bar', '-')} |")
    L += ["", "## Stratejiler", "", "| grup | kart(lar) | seri | işlem | PF | getiri | maks. düşüş | şu anki pozisyon | giriş | stop |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for g, x in D.groupby("grup", sort=True):
        r = x.iloc[0]; ayni = x[["n", "getiri", "acik_yon"]].round(12).drop_duplicates().shape[0] == 1
        kart = " = ".join(f"{k}:{i}" for k, i in zip(x.kume, x.id)) + ("" if ayni else " (UYARI: kartlar artık farklı sonuç veriyor)")
        L.append(f"| {g} | {kart} | {r.seri} | {int(r.n)} | {_y(r.pf, False)} | {_y(r.getiri)} | {_y(r.maks_dusus)} | "
                 f"{yon[int(r.acik_yon)]} | {_y(r.acik_giris, False)} | {_y(r.acik_stop, False)} |")
    t = D.drop_duplicates("grup")
    L += ["", f"Tekil strateji ortalama getiri: {_y(float(t.getiri.mean()))} · pozitif: {int((t.getiri > 0).sum())}/{len(t)} · "
          f"açık LONG {int((t.acik_yon == 1).sum())}, SHORT {int((t.acik_yon == -1).sum())}", ""]
    if len(I):
        L += ["## Son işlemler (en yeni 20)", "", "| kart | seri | giriş | çıkış | yön | getiri | durum |", "|---|---|---|---|---|---|---|"]
        for _, r in I.sort_values("giris", ascending=False).head(20).iterrows():
            L.append(f"| {r.id} | {r.seri} | {r.giris} | {r.cikis} | {yon[int(r.yon)]} | {_y(r.getiri)} | {'açık' if r.acik else 'kapandı'} |")
    else:
        L += ["Henüz paper işlemi yok."]
    (cikti / "PAPER.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def ana(cikti: Path):
    cikti.mkdir(parents=True, exist_ok=True)
    tmp = cikti / ".veri"; tmp.mkdir(exist_ok=True)
    zaman = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M")
    bilgi = veri_indir(tmp)
    A = pd.read_csv(ADAY)[["kume", "id", "seri", "grup"]]
    A = A[A.seri.map(lambda s: bilgi.get(s, {}).get("durum") == "tamam")]
    ozet, islem = [], []
    for aile, kumeler in (("kitap", ("A", "B")), ("ma", ("MA_G", "MA_S"))):
        s = A[A.kume.isin(kumeler)].to_dict("records")
        if not s: continue
        p = subprocess.run([sys.executable, __file__, "--aile", aile, "--veri", str(tmp)], input=json.dumps(s),
                           capture_output=True, text=True, timeout=1200)
        if p.returncode != 0:
            raise SystemExit(f"{aile} ailesi hata verdi:\n{p.stderr[-3000:]}")
        o = json.loads(p.stdout.strip().splitlines()[-1]); ozet += o["ozet"]; islem += o["islem"]
    D = pd.DataFrame(ozet).sort_values(["grup", "kume", "id"]); I = pd.DataFrame(islem)
    D.to_csv(cikti / "durum.csv", index=False); I.to_csv(cikti / "islemler.csv", index=False)
    g = D.assign(kosu=zaman)[["kosu", "grup", "kume", "id", "seri", "n", "getiri", "acik_yon", "son_bar"]]
    gp = cikti / "gecmis.csv"; g.to_csv(gp, mode="a", header=not gp.exists(), index=False)
    json.dump(bilgi, open(cikti / "veri.json", "w"), ensure_ascii=False, indent=1)
    rapor(cikti, D, I, bilgi, zaman)
    for f in tmp.iterdir(): f.unlink()
    tmp.rmdir()
    eksik = [a for a, b in bilgi.items() if b["durum"] != "tamam"]
    print(f"BİTTİ {zaman}: {len(D)} kart, {len(I)} işlem" + (f"; VERİ ALINAMADI: {eksik}" if eksik else ""))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--cikti"); ap.add_argument("--aile"); ap.add_argument("--veri")
    x = ap.parse_args()
    if x.aile:
        s = json.loads(sys.stdin.read())
        out = aile_kitap(Path(x.veri), s) if x.aile == "kitap" else aile_ma(Path(x.veri), s)
        print(json.dumps(out, default=float))
    else:
        ana(Path(x.cikti).resolve())
