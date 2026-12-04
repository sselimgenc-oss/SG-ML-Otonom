# btcbot — BTCUSDT perp trend botu (paper-only)

Durum: dev sonucu **kenar yok** (bkz. `docs/SONUC.md`); bot yalnız paper'da çalışır, canlı kilitli. Plan: `PLAN.md`.

## Kurulum
    pip install -e .[dev]
    pytest -q

## Komutlar (`--config config_v2.yaml` v2, varsayılan `config.yaml` v1)
    python -m btcbot.run download                      # data.binance.vision -> data/ (gitignored)
    python -m btcbot.run backtest                      # A kolu dev
    python -m btcbot.run wf --config config_v2.yaml    # dev WF raporu (A/B/C/D)
    python -m btcbot.run paper --config config_v2.yaml --replay 2026-11-01   # indirilen veriden oynat
    python -m btcbot.run paper --config config_v2.yaml                       # canlı poll (fapi; geo-blokta 451)
    python -m btcbot.run reset                         # DD/hata durmasını elle kaldır
    python -m btcbot.run holdout                       # TEK ATIŞ (holdout.lock); onay olmadan çalıştırma

## Güvenlik
- Kill switch (fail-closed): `KILL` dosyası, günlük -2R, tepe-dip DD 8R, bayat veri (> 2 bar), ardışık hata 5.
  Yeni giriş durur; açık pozisyonun stop/hedefi korunur. DD/hata durması yalnız `reset` ile kalkar.
- Durum: `state/state.json` (atomik), `state/trades.csv`. Modeller `models/` (aylık yeniden eğitim, otomatik).
- `live`: `live.enabled: true` VE `GATE_PASSED` dosyası yoksa başlamaz; emir kodu yazılmadı.
