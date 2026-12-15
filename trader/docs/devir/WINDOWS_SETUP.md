# Windows + Google Antigravity Kurulum Talimatları (`WINDOWS_SETUP.md`)

## 1. Ön Koşullar
- **Windows 10 / 11** (64-bit)
- **Python 3.12.10** (`requires-python >=3.11`; yerel doğrulama Python 3.12.10 ile yapıldı)
- **Git for Windows** (`2.56.1` doğrulandı)
- **Google Antigravity** (proje kökü `C:\Projects\SG-ML-Otonom`; kök dizindeki `GEMINI.md` otomatik bağlam sağlar)

## 2. Proje Kökünde İzole Sanal Ortam (`.venv`) ve Bağımlılık Kurulumu (PowerShell)
Linux hedefli `trader/requirements.lock` dosyası Windows'ta doğrudan uygulanmaz. Proje kökünde izole `.venv` oluşturulur:

```powershell
cd C:\Projects\SG-ML-Otonom
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements_windows.txt
.\.venv\Scripts\python.exe -m pip install -e trader --no-deps --no-build-isolation
```

*Not:* Canlı işlem bağımlılıkları (`websockets`) kurulmaz; `tzdata` paketi `pandas` ile birlikte kurulur ve Python `zoneinfo` (BIST/ABD/CME takvimleri) için gereklidir.

## 3. Kurulum Doğrulaması
```powershell
.\.venv\Scripts\python.exe -c "import trader_core, trader_engine, trader_engine.swing; print('OK:', len(trader_engine.swing.SUPPORTED_15_PAIRS))"
```

## 4. Çapraz Platform Güvenlik Notları
- Dosya kilitleri (`StateStore`, `EntryPause`, `ban_store`, `risk_ladder`, `feed`), disk alanı denetimi ve tepe bellek ölçümü `trader_core/filelock.py` üzerinden hem Linux/POSIX hem Windows'ta (Win32 `LockFileEx`, `shutil.disk_usage`, `GetProcessMemoryInfo`) çalışır.
- Canlı/testnet API anahtarı veya `.env` dosyası oluşturma; canlı yürütme `LiveExecutionDisabledError` ile kilitlidir.
- Holdout dönemi (`>= 2026-05-01`) verilerine erişme.
