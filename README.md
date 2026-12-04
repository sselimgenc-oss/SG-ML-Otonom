# sgbot — çoklu enstrüman price-action + ML-filtre botu (paper-only)

GATE: FAIL — kenar kanıtlanmadı; paper sonuçları kanıt değildir

## Durum (dürüst)
- BTC: dev sonucu **kenar yok** (bkz. `docs/SONUC.md`).
- XAU / SPX / OIL: dev verisi yok (PLAN §11.3); kapı kararı verilmez, yalnız ileri paper. Canlı emir kodu yazılmadı, canlı kilitli. Plan: `PLAN.md`.

## Enstrümanlar (`config*.yaml` -> `instruments:`)
| ad | sembol | market | vekil notu | geçmiş başlangıcı | ML |
|--|--|--|--|--|--|
| BTC | BTCUSDT | um perp | doğrudan | 2020-01 | filter |
| XAU | XAUUSDT | um perp | altın perp (yalnız futures); dev yok | 2025-12 | shadow (kaynak BTC) |
| SPX | SPYUSDT | um perp | SPY ETF perp = S&P 500 vekili. **SPXUSDT meme coin, kullanılmaz** | 2026-04 | shadow (kaynak BTC) |
| OIL | CLUSDT | um perp | WTI ham petrol perp | 2026-04 | shadow (kaynak BTC) |

- XAU/SPX/OIL: dev verisi yok (PLAN §11.3), `wf: false` -> `wf`/`holdout`/`backtest` reddedilir (veri holdout; kapı kararı verilmez, yalnız ileri paper). Dev yalnız BTCUSDT'de.
- shadow: skor BTC'nin son modeliyle hesaplanır, trades/state'e yazılır, işlemi asla engellemez.
- SPX/OIL/XAU slippage değerleri BTC'nin 2 katı: varsayım, doğrulanmadı.
- Portföy: enstrümanlar arası toplam açık risk <= `portfolio.max_open_r` (3.0); aşılırsa giriş atlanır ve loglanır.
- Feed: `fapi.binance.com` (yalnız futures). Sessiz kaynak değişimi yok; 451 o enstrümanı durdurur, diğerleri sürer.
- **Canlı paper nerede koşar:** bu geliştirme sunucusundan (2026-12-04 testi) `fapi` 451 döndürüyor: tüm enstrümanlar `halted: feed`. Dört enstrümanın canlı paper'ı için Binance futures'a erişebilen bir makine gerekir; o zamana kadar `--replay` ile oynatılır.

## GitHub Actions paper
Sunucusuz saatlik paper: `.github/workflows/paper.yml` (cron `17 * * * *` + elle `workflow_dispatch`; Actions sekmesi -> paper -> Run workflow).
- Her koşu `python -m sgbot.run catchup --inst all --config config_v2.yaml`: her enstrüman bağımsız önbelleği son KAPALI bara tamamlar (`fapi`; 418/451'de binance.vision günlük dosyaları + geçmiş aylar için aylık) ve kalıcı Engine'i state'teki `last_bar`'dan sonraki her kapalı barda sırayla ilerletir (replay ile aynı kod; split koşu = tek replay, testli). İlk koşu `paper.start` (2026-12-01) öncesine gitmez.
- Kaynak sessiz değişmez: `feed_src` (live|daily_dump) state'e, her işlem satırının `source` alanına yazılır (örn. `CLUSDT@um/daily_dump`).
- **GitHub IP'lerinden `fapi` büyük olasılıkla 451 verir (doğrulanmadı) -> dört enstrüman da günlük dosyalara düşer, veri ~1 gün gecikmeli** (dosyalar ~1 gün sonra yayımlanır). Bu paper = **"yaklaşık 1 gün gecikmeli deterministik simülasyon"**: backtest-paper sapması tanım gereği ~0'dır, icra gerçekçiliğini ölçmez; canlı öncesi gerçek zamanlı kotasyonla ayrı gölge aşaması şart (PLAN §13).
- Bayatlık: veri en son kapalı bardan `paper.max_lag_hours` (live 6, daily_dump 54 saat) eskiyse o enstrüman `halted: stale` (yeni giriş yok, veri tazelenince kalkar).
- Portföy limiti koşu içinde bar-zamanı sırasıyla uygulanır.
- State: `paper-durum` orphan dalında `state/<INST>/state.json`, `trades.csv`, ve okunur özet `state/DURUM.md` (feed_src, last_bar, pozisyon, işlem sayısı, net R, durma, GATE FAIL satırı). Her koşu değişim varsa `paper: <UTC>` commit'i atar. data/ ve models/ (v4: models_v4/) `actions/cache` ile (ay anahtarlı) taşınır.
- Bir enstrüman hata verirse diğerleri sürer; hepsi hata verirse state itildikten sonra iş kırmızı biter.
- GATE FAIL: sonuçlar kanıt değildir.

## Kurulum
    pip install -e .[dev]
    pytest -q

## Komutlar (`--inst BTC|XAU|SPX|OIL|all`, varsayılan BTC; `--config config_v2.yaml` = D1, `config_v4.yaml` = D2 (PLAN §14, state_v4/ ve models_v4/))
    python -m sgbot.run download --inst all --config config_v2.yaml   # aylık + bu ayın günlük dosyaları -> data/ (gitignored)
    python -m sgbot.run backtest --inst BTC --config config_v2.yaml   # A kolu (yalnız dev'i olan enstrüman; XAU/SPX/OIL reddedilir)
    python -m sgbot.run wf --config config_v2.yaml                    # dev WF (A/B/C/D); wf:false enstrümanda reddedilir
    python -m sgbot.run paper --inst all --config config_v2.yaml --replay 2026-11-01   # indirilen veriden oynat
    python -m sgbot.run paper --inst all --config config_v2.yaml      # canlı poll, tek döngü, her enstrümanın kendi state'i
    python -m sgbot.run reset --inst XAU                              # DD/hata/feed durmasını elle kaldır
    python -m sgbot.run holdout                                       # TEK ATIŞ (holdout.lock); onay olmadan çalıştırma

## Güvenlik
- Kill switch (fail-closed): `KILL` dosyası, günlük -2R, tepe-dip DD 8R, bayat veri (> 2 bar), ardışık hata 5, feed engeli (418/451).
  Yeni giriş durur; açık pozisyonun stop/hedefi korunur.
- Durum: `state/<INST>/state.json` (atomik, heartbeat dahil; BTC: `state/`; D2: `state_v4/`), `trades.csv` (enstrüman, kaynak, cfg sha256, model sürümü, ml_mode, ml_score).
- Her rapor "GATE: FAIL ..." satırını taşır; yalnız `GATE_PASSED` (BTC) / `GATE_PASSED_<INST>` dosyası varsa kalkar.
- `live`: yalnız `live.enabled: true` VE gate dosyası (`GATE_PASSED`, enstrüman için `gate_file`) varsa başlar; aksi halde `SystemExit`. Emir kodu yazılmadı.
