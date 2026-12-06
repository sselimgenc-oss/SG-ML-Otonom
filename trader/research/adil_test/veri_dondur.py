"""Adil test için veriyi BİR KEZ dondurur (bunu oturumlar ÇALIŞTIRMAZ; veri/ depoda hazırdır).

Kaynak: BTC, XAU, SPX, BRENT = kitap_test/data (A ve B testlerinin kullandığı dosyalar, aynen);
ETH = Binance data-api.binance.vision (kitap_test/veri.py'deki aynı indirme işlevi).
Kesim: açılış zamanı 2026-12-06 00:00 UTC'den önceki barlar (indirme anında tamamlanmamış son bar atılır).
Çıktı: veri/<AD>_<TF>.csv.gz ve veri/MANIFEST.json (kaynak, ilk/son bar, bar sayısı, sha256).
"""
import gzip, hashlib, json, os, sys
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
KITAP = HERE.parent / "kitap_test"
KESIM = pd.Timestamp("2026-12-06", tz="UTC")

if __name__ == "__main__":
    os.chdir(KITAP); sys.path.insert(0, str(KITAP))
    import veri as kv
    parca = {}
    for ad, dosya, kaynak in [("BTC_1d", "BTC_1d", "Binance BTCUSDT"), ("BTC_4h", "BTC_4h", "Binance BTCUSDT"),
                              ("XAU_1d", "XAU_1d", "Yahoo GC=F"), ("SPX_1d", "SPX_1d", "Yahoo ^GSPC"),
                              ("BRENT_1d", "PETROL_1d", "Yahoo BZ=F (Brent)")]:
        parca[ad] = (pd.read_csv(KITAP / "data" / f"{dosya}.csv", index_col=0, parse_dates=True), kaynak + " (kitap_test/data kopyası)")
    for tf in ("1d", "4h"):
        parca[f"ETH_{tf}"] = (kv.binance("ETHUSDT", tf), "Binance ETHUSDT")
    man = {}
    for ad, (df, kaynak) in sorted(parca.items()):
        df = df[df.index < KESIM][["open", "high", "low", "close", "volume"]]
        df.index.name = "t"
        assert df.index.is_monotonic_increasing and not df.index.duplicated().any() and not df[["open", "high", "low", "close"]].isna().any().any()
        ham = df.to_csv().encode()
        with open(HERE / "veri" / f"{ad}.csv.gz", "wb") as f:
            f.write(gzip.compress(ham, mtime=0))
        man[ad] = {"kaynak": kaynak, "ilk": str(df.index[0]), "son": str(df.index[-1]), "bar": len(df),
                   "sha256": hashlib.sha256(ham).hexdigest()}
        print(ad, man[ad])
    json.dump(man, open(HERE / "veri" / "MANIFEST.json", "w"), ensure_ascii=False, indent=1)
