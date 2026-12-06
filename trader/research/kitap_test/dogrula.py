"""Strateji modüllerini denetler: python3 dogrula.py stratejiler/a1.py [...]
1) Modül STRATEJILER (id->fonksiyon), KODLANMADI (id->neden), NOT (id->not) sözlüklerini tanımlar.
2) Kaynak kodda ileriye bakan ifade yok (shift(-, .iloc[i+, center=True).
3) Her fonksiyon BTC_1d verisinde hatasız çalışır, dict döndürür, long_giris/short_giris'ten en az biri var.
4) İleriye bakmama: veri son 300 barı kesilerek yeniden hesaplanır; ortak geçmişte sinyaller aynı olmalı.
Çıktı: her id için TAMAM / HATA:<neden>. Çıkış kodu 0 = hepsi tamam."""
import sys, re, importlib.util, traceback
import pandas as pd
sys.path.insert(0, ".")
df = pd.read_csv("data/BTC_1d.csv", index_col=0, parse_dates=True)
YASAK = re.compile(r"shift\(\s*-|center\s*=\s*True|\.iloc\[[^\]]*\+|bfill|backfill")
KEYS = ("long_giris", "short_giris", "long_cikis", "short_cikis")
kotu = 0
for yol in sys.argv[1:]:
    src = open(yol).read()
    if YASAK.search(src): print(yol, "HATA: ileriye bakan ifade:", YASAK.search(src).group(0)); kotu += 1
    spec = importlib.util.spec_from_file_location("m", yol); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    for k, f in m.STRATEJILER.items():
        try:
            r = f(df.copy())
            assert isinstance(r, dict) and any(r.get(x) is not None for x in ("long_giris", "short_giris")), "giris yok"
            r2 = f(df.iloc[:-300].copy()); n = len(df) - 300
            for x in KEYS:
                if r.get(x) is None: continue
                a = pd.Series(r[x], index=df.index).fillna(False).astype(bool).iloc[:n].to_numpy()
                b = pd.Series(r2[x], index=df.index[:n]).fillna(False).astype(bool).to_numpy()
                assert (a == b).all(), f"ileriye bakma: {x}"
            ns = int(pd.Series(r.get("long_giris", False), index=df.index).fillna(False).astype(bool).sum() + pd.Series(r.get("short_giris", False), index=df.index).fillna(False).astype(bool).sum())
            print(k, "TAMAM", "sinyal", ns)
        except Exception as e:
            kotu += 1; print(k, "HATA:", repr(e)[:200])
    print(yol, "toplam", len(m.STRATEJILER), "kodlandı,", len(m.KODLANMADI), "kodlanmadı")
sys.exit(1 if kotu else 0)
