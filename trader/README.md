# Trader - Binance USDT-M vadeli islem botu

Kendi motorumuzla (`trader_engine`) calisan, once sahte para (paper) sonra canli Binance global
USDT-M vadeli islem botu. Tek ornek calisir: **learner**. Paper profili `neon_v1` stratejisini BTC/USDT ve XAU/USDT üzerinde seçer; XAU isteğe bağlı çifttir. Canlı profil ayrı olarak `bos` stratejisini ve kendi geniş evrenini korur. Ogrenme ML1 uzerinden yapilir (`trader_engine/ml1_ogren.py`).
Ikiz (twin) DD-12'de, ders sistemi 25 Kasim'da kaldirildi.

Belgeler: `docs/README.md` (motor, strateji, ml, risk, veri, arayuz, operasyon, denetim, devir).
Tasarim kararlari: `docs/devir/tasarim-kararlari.md`. Motor birim sartnameleri: `docs/motor/00-index.md`.

## Klasor yapisi

```
config/engine.*.json      motor ayarlari (base + bot/mod ustleri), budget.json, panel.json
deploy/                   systemd birimleri ve install.sh (sunucu kurulumu)
shared/                   ortak dosyalar (KILL)
src/trader_core/          cekirdek: risk, rejim, sinyal, defter, saglik, telegram
src/trader_engine/        kendi motoru: feed, saat/bar, paper/canli broker, backtester, ML1 koprusu
src/trader_ml/            ML1 model, ozellik ve grup kodu
src/trader_reports/       salt okunur raporlar
src/trader_panel/         web paneli
paket/ortak_ogrenme/      baska botla paylasilan ogrenme paketi
docs/                     belgeler (ana parcalara gore)
research/                 arastirma araclari (backtest tanilama, PBO, holdout, ML1 paketleri)
scripts/                  fetch_binance_vision.py, download_data.sh, smoke_binance.sh, servis girisleri
var/                      calisma verisi (gitignore'da): var/history = gecmis feather verisi
user_data/                bota ozel sqlite dosyalari (butce) (gitignore'da)
tests/                    pytest testleri
```

## Gecmis veri

`api.binance.com` / `fapi.binance.com` erisilemiyorsa gecmis veri `data.binance.vision` arsivinden gelir:

```bash
./scripts/download_data.sh                       # var/history altina (idempotent, sha256 dogrular)
python scripts/fetch_binance_vision.py --help    # --history-dir, --tfs, --end ...
```

- Dosyalar `var/history/<PAIR>_USDT_USDT-<tf>-futures|mark|funding_rate.feather` (yalniz `pyarrow` ile okunur);
  ham zip onbellegi `var/vision_raw/`. Adlandirma bizim sozlesmemizdir.
- Funding verisi ayin sonunda yayinlanir; icinde bulunulan ayin funding'i eksiktir.

## Backtest

```bash
PYTHONPATH=src python -m trader_engine backtest --id <ad> --period IS --tf 1h
PYTHONPATH=src python research/run_bt_engine.py --id 1h_IS_f2_s2 --period IS --fee-mult 2 --slip-bps 2 --tf 1h
```

Kilitli donem (2026-05-01 -> 2026-11-01) reddedilir.

## Sunucu

Binance ABD IP'lerini HTTP 451 ile engeller; sunucu Frankfurt'ta olmali. Kurulum: `deploy/install.sh`
(`docs/operasyon/sunucu-kurulum.md`). `./scripts/smoke_binance.sh` iki satirda da HTTP 200 beklenir.

## Test

```bash
python -m venv .venv && .venv/bin/pip install -e '.[dev]' && .venv/bin/pytest
```
