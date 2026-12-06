"""Geri test verisini indirir.

Kaynaklar:
  - BTC/USDT, ETH/USDT: Binance (data-api.binance.vision), 1d ve 4h
  - XAUUSD -> Yahoo GC=F (vadeli altın), BZ=F (Brent), ^GSPC (SPX500); yalnız 1d

Çıktı: data/<ad>_<tf>.csv (date,open,high,low,close,volume), UTC.
Veri commit edilmez (.gitignore). Başarısız indirmeler data/indir_log.json'a yazılır;
sahte veri üretilmez.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
START = dt.datetime(2019, 1, 1, tzinfo=dt.timezone.utc)  # 2020 öncesi ısınma (MA200) için
UA = {"User-Agent": "Mozilla/5.0 (research backtest; contact-free)"}

BINANCE_SERIES = [("BTC", "BTCUSDT", "1d"), ("BTC", "BTCUSDT", "4h"),
                  ("ETH", "ETHUSDT", "1d"), ("ETH", "ETHUSDT", "4h")]
YAHOO_SERIES = [("XAU", "GC=F", "1d"), ("BRENT", "BZ=F", "1d"), ("SPX", "^GSPC", "1d")]


def _ctx() -> ssl.SSLContext:
    cafile = os.environ.get("SSL_CERT_FILE") or ("/root/.ccr/ca-bundle.crt" if os.path.exists("/root/.ccr/ca-bundle.crt") else None)
    return ssl.create_default_context(cafile=cafile) if cafile else ssl.create_default_context()


def _get(url: str, retries: int = 6) -> bytes:
    last = None
    for k in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30, context=_ctx()) as r:
                return r.read()
        except urllib.error.HTTPError as e:  # 429 / 451 / 5xx
            last = e
            if e.code in (451, 403, 400):
                break
            time.sleep(2 ** k)
        except Exception as e:  # ağ hatası
            last = e
            time.sleep(2 ** k)
    raise RuntimeError(f"indirilemedi: {url[:120]} -> {last}")


def _ms(t: dt.datetime) -> int:
    return int(t.timestamp() * 1000)


def indir_binance(symbol: str, interval: str) -> list[list]:
    rows: list[list] = []
    start = _ms(START)
    end = _ms(dt.datetime.now(dt.timezone.utc))
    while start < end:
        q = urllib.parse.urlencode({"symbol": symbol, "interval": interval,
                                    "startTime": start, "limit": 1000})
        data = json.loads(_get(f"https://data-api.binance.vision/api/v3/klines?{q}"))
        if not data:
            break
        rows.extend(data)
        nxt = data[-1][0] + 1
        if nxt <= start:
            break
        start = nxt
        time.sleep(0.2)
    out = []
    for r in rows:
        out.append([dt.datetime.fromtimestamp(r[0] / 1000, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                    r[1], r[2], r[3], r[4], r[5]])
    # tekrarları temizle
    seen, uniq = set(), []
    for r in out:
        if r[0] not in seen:
            seen.add(r[0]); uniq.append(r)
    return uniq


def indir_yahoo(symbol: str) -> list[list]:
    p1 = int(START.timestamp())
    p2 = int(dt.datetime.now(dt.timezone.utc).timestamp()) + 86400
    q = urllib.parse.urlencode({"period1": p1, "period2": p2, "interval": "1d", "events": "history"})
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol, safe='')}?{q}"
    j = json.loads(_get(url))
    res = j["chart"]["result"][0]
    ts = res["timestamp"]
    qd = res["indicators"]["quote"][0]
    out = []
    for k, t in enumerate(ts):
        o, h, l, c = qd["open"][k], qd["high"][k], qd["low"][k], qd["close"][k]
        if None in (o, h, l, c):
            continue
        v = qd["volume"][k] if qd.get("volume") else 0
        out.append([dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), o, h, l, c, v or 0])
    return out


def yaz(ad: str, tf: str, rows: list[list]) -> None:
    DATA.mkdir(exist_ok=True)
    with open(DATA / f"{ad}_{tf}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "open", "high", "low", "close", "volume"])
        w.writerows(rows)


def main() -> int:
    DATA.mkdir(exist_ok=True)
    log: dict[str, dict] = {}
    for ad, sym, tf in BINANCE_SERIES:
        key = f"{ad}_{tf}"
        try:
            rows = indir_binance(sym, tf)
            yaz(ad, tf, rows)
            log[key] = {"kaynak": "Binance data-api.binance.vision", "sembol": sym, "satir": len(rows),
                        "ilk": rows[0][0] if rows else None, "son": rows[-1][0] if rows else None}
            print(key, len(rows), "satır")
        except Exception as e:
            log[key] = {"hata": str(e)}
            print(key, "HATA", e, file=sys.stderr)
    for ad, sym, tf in YAHOO_SERIES:
        key = f"{ad}_{tf}"
        try:
            rows = indir_yahoo(sym)
            yaz(ad, tf, rows)
            log[key] = {"kaynak": "Yahoo chart API", "sembol": sym, "satir": len(rows),
                        "ilk": rows[0][0] if rows else None, "son": rows[-1][0] if rows else None}
            print(key, len(rows), "satır")
        except Exception as e:
            log[key] = {"hata": str(e)}
            print(key, "HATA", e, file=sys.stderr)
    (DATA / "indir_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
