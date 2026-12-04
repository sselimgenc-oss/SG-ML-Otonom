# sgbot — çoklu enstrüman price-action + ML-filtre botu (paper-only)

GATE: FAIL — kenar kanıtlanmadı; paper sonuçları kanıt değildir

## Durum (dürüst)
- BTC: dev sonucu **kenar yok** (bkz. `docs/SONUC.md`).
- XAU / SPX / OIL: **henüz değerlendirilmedi.** Canlı emir kodu yazılmadı, canlı kilitli. Plan: `PLAN.md`.

## Enstrümanlar (`config*.yaml` -> `instruments:`)
| ad | sembol | market | vekil notu | geçmiş başlangıcı | ML |
|--|--|--|--|--|--|
| BTC | BTCUSDT | um perp | doğrudan | 2020-01 | filter |
| XAU | PAXGUSDT | spot | PAXG = tokenize altın, XAUUSD vekili; backtest+paper tek kaynak; funding yok | 2020-09 | filter |
| SPX | SPYUSDT | um perp | SPY ETF perp = S&P 500 vekili. **SPXUSDT meme coin, kullanılmaz** | 2026-04 | shadow (kaynak BTC) |
| OIL | CLUSDT | um perp | WTI ham petrol perp | 2026-04 | shadow (kaynak BTC) |

- SPX/OIL: veri çok kısa, `wf: false` -> `wf`/`holdout` reddedilir; `backtest` çalışır ("örneklem çok kısa, kanıt değildir").
- shadow: skor BTC'nin son modeliyle hesaplanır, trades/state'e yazılır, işlemi asla engellemez.
- SPX/OIL/XAU slippage değerleri BTC'nin 2 katı: varsayım, doğrulanmadı.
- Portföy: enstrümanlar arası toplam açık risk <= `portfolio.max_open_r` (3.0); aşılırsa giriş atlanır ve loglanır.
- Feed: spot `data-api.binance.vision`, um `fapi.binance.com`. Sessiz kaynak değişimi yok; 451 o enstrümanı durdurur, diğerleri sürer.
- **Canlı paper nerede koşar:** bu geliştirme sunucusundan (2026-12-04 testi) `fapi` 451 döndürüyor: yalnız XAU canlı akıyor, BTC/SPX/OIL `halted: feed`. Dört enstrümanın canlı paper'ı için Binance futures'a erişebilen bir makine gerekir; o zamana kadar `--replay` ile oynatılır.

## Kurulum
    pip install -e .[dev]
    pytest -q

## Komutlar (`--inst BTC|XAU|SPX|OIL|all`, varsayılan BTC; `--config config_v2.yaml` v2)
    python -m sgbot.run download --inst all --config config_v2.yaml   # aylık + bu ayın günlük dosyaları -> data/ (gitignored)
    python -m sgbot.run backtest --inst XAU --config config_v2.yaml   # A kolu
    python -m sgbot.run wf --config config_v2.yaml                    # dev WF (A/B/C/D); wf:false enstrümanda reddedilir
    python -m sgbot.run paper --inst all --config config_v2.yaml --replay 2026-11-01   # indirilen veriden oynat
    python -m sgbot.run paper --inst all --config config_v2.yaml      # canlı poll, tek döngü, her enstrümanın kendi state'i
    python -m sgbot.run reset --inst XAU                              # DD/hata/feed durmasını elle kaldır
    python -m sgbot.run holdout                                       # TEK ATIŞ (holdout.lock); onay olmadan çalıştırma

## Güvenlik
- Kill switch (fail-closed): `KILL` dosyası, günlük -2R, tepe-dip DD 8R, bayat veri (> 2 bar), ardışık hata 5, feed engeli (418/451).
  Yeni giriş durur; açık pozisyonun stop/hedefi korunur.
- Durum: `state/<INST>/state.json` (atomik, heartbeat dahil; BTC: `state/`), `trades.csv` (enstrüman, kaynak, cfg sha256, model sürümü, ml_mode, ml_score).
- Her rapor "GATE: FAIL ..." satırını taşır; yalnız `GATE_PASSED` (BTC) / `GATE_PASSED_<INST>` dosyası varsa kalkar.
- `live`: `live.enabled: true` VE gate dosyası yoksa başlamaz; emir kodu yazılmadı.
