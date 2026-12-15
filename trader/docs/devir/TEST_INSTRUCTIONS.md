# Test Çalıştırma Talimatları (`TEST_INSTRUCTIONS.md`)

Tüm komutlar `C:\Projects\SG-ML-Otonom\trader` dizininde, proje kökündeki `..\.venv\Scripts\python.exe` ile çalıştırılır.

```powershell
cd C:\Projects\SG-ML-Otonom\trader
$env:PYTHONPATH = "src;paket"
```

## 1. FAZ A+B+C + Paket 1/2 Çekirdek & Entegrasyon Paketi (73 Test)
```powershell
..\.venv\Scripts\python.exe -m pytest -v `
  tests/engine/test_windows_cross_platform_locks.py `
  tests/engine/test_faz_ab_transformation.py `
  tests/engine/test_faz_ab_r1_integration.py `
  tests/engine/test_faz_c_and_ab_r2.py `
  tests/engine/test_faz_c_audit_and_integration.py
```
Beklenen: **73 passed** (3 + 30 + 11 + 9 + 20).

## 2. Mimari, Envanter, Bağımlılık Yönü ve Import Ağırlığı (5 Dosya, 29 Test)
```powershell
..\.venv\Scripts\python.exe -m pytest -v `
  tests/engine/test_engine_module_inventory.py `
  tests/engine/test_engine_dependency_direction.py `
  tests/engine/test_no_framework_imports.py `
  tests/engine/test_engine_import_weight.py `
  tests/engine/test_engine_no_risk_constants.py
```
Beklenen: **29 passed**.

## 3. PaperBroker, Ledger ve ML1 Paper Gate (457 Test)
```powershell
..\.venv\Scripts\python.exe -m pytest -q `
  tests/engine/test_engine_03_impl_smoke.py `
  tests/engine/test_engine_03_spec.py `
  tests/test_ledger_impl_smoke.py `
  tests/test_ledger_spec.py `
  tests/test_ledger_v2_spec.py `
  tests/test_ledger_v3_ml_filter.py `
  tests/test_ledger_list_closed.py `
  tests/ml1/test_ml1_paper_gate.py
```
Beklenen: **457 passed, 1 skipped, 0 failed**.

## 4. Korunan FAZ 1 FINAL Neon Paketi (489 Test)
*PowerShell'de wildcard (`*`) manuel genişletilmelidir:*
```powershell
$neonFiles = @(Get-ChildItem tests/engine/test_neon*.py | ForEach-Object { $_.FullName }) + @((Resolve-Path tests/test_neon_v1.py).Path)
..\.venv\Scripts\python.exe -m pytest -q $neonFiles
```

## 5. Bilinen Kasıtlı / Mevcut Başarısızlıklar (Silme veya Gevşetme)
- **Sınıf C (148 node ID — kasıtlı `LiveExecutionDisabledError` kilidi):** `tests/engine/test_smoke_live.py` (35), `tests/engine/test_smoke_testnet.py` (36), `tests/engine/test_risk_ladder_impl.py` (42 kısmi), `tests/engine/test_risk_ladder_spec.py` (kısmi) — toplam **148 failed**, 140 passed, 12 skipped.
- **Sınıf A (3 node ID — temiz HEAD `0f28f37` mevcut hataları):** `tests/test_kume_risk_ve_hiz.py` (`test_ayar_yuklenir_ve_risk_config_kume_tasir`, `test_ayar_dogrulama[<lambda>2]`, `test_paper_live_kume_esit`) — `engine.paper.json` 2-çift profilinden kaynaklı, FAZ A/B/C ile ilgisiz.
