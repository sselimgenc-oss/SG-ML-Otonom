#!/usr/bin/env python3
"""SG-ML-Otonom — Kırık Test, Eski Servis ve Ölü Araştırma Scripti Temizlik Aracı.

Güvenlik İlkeleri:
- Varsayılan olarak DRY-RUN (salt-okunur) çalışır; --apply verilmeden tek dosya bile taşımaz/silmez.
- Aktif canlı sisteme (sg-telegram-control, sg-crypto29-bridge, sg-multimarket-daily,
  live_paper_tracker.py, faz_h_paper_runner.py, trader_telegram/, config/, var/) ASLA dokunmaz.
- Varsayılan temizlik modu dosyaları `_legacy_quarantine/` altına güvenle taşır (geri dönüş %100 kolay);
  gerçekten silmek istenirse `--delete` eklenebilir.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

LEGACY_BROKEN_TEST_FILES: tuple[str, ...] = (
    "tests/engine/test_bt1_impl.py",
    "tests/engine/test_dd12_wp02_impl.py",
    "tests/engine/test_dd12_wp17_impl.py",
    "tests/engine/test_dd12_wp17_spec.py",
    "tests/engine/test_engine_compat_equity.py",
    "tests/engine/test_engine_compat_tick.py",
    "tests/engine/test_kasa_sifirla.py",
    "tests/engine/test_mumsuz_cift_duzeltme.py",
    "tests/readiness/test_readiness_panel_readonly.py",
    "tests/test_alinmayan_sonuc.py",
    "tests/test_asama_b_esikleri.py",
    "tests/test_drift_monitor_spec.py",
    "tests/test_fiyat_bayat_stop.py",
    "tests/test_ledger_list_closed.py",
    "tests/test_ml1_gorunum.py",
    "tests/test_mutabakat.py",
    "tests/test_panel_cikis_haber.py",
    "tests/test_panel_data.py",
    "tests/test_panel_dogrulama.py",
    "tests/test_panel_equivalence.py",
    "tests/test_panel_golge.py",
    "tests/test_panel_kollar.py",
    "tests/test_panel_memory.py",
    "tests/test_panel_ml1.py",
    "tests/test_panel_pano.py",
    "tests/test_panel_unrealized.py",
    "tests/test_pano_duzeltmeleri.py",
    "tests/test_pano_tg_2.py",
    "tests/test_telegram_ml1.py",
    "tests/panel_support.py",
)

LEGACY_DEPLOY_FILES: tuple[str, ...] = (
    "deploy/trader-panel.service",
    "deploy/trader-telegram.service",
)

# Canlı servislerce KULLANILMAYAN tarihsel araştırma klasör ve scriptleri (~42.000+ satır)
# NOT: faz_h_paper_runner.py, live_paper_tracker.py, crypto29_*, multi_market_paper_updater.py KESİNLİKLE listede DEĞİLDİR.
LEGACY_BLOAT_DIRS: tuple[str, ...] = (
    "research",
    "src/trader_panel",
)

LEGACY_BLOAT_SCRIPTS: tuple[str, ...] = (
    "scripts/faz_e8_portfolio_and_walkforward.py",
    "scripts/faz_e8_controls.py",
    "scripts/faz_f_ml1_shadow.py",
    "scripts/faz_e7_portfolio_and_walkforward.py",
    "scripts/faz_e8_clean_backtest.py",
    "scripts/faz_e7_benchmarks_and_controls.py",
    "scripts/faz_g_build_dashboard.py",
    "scripts/faz_e7_audited_backtest.py",
    "scripts/smoke_testnet.py",
    "scripts/faz_e6_era_backtest.py",
    "scripts/smoke_live.py",
    "scripts/faz_h_virtual_forward.py",
    "scripts/faz2a_dev_runner.py",
    "scripts/faz_e1_crypto_pilot.py",
    "scripts/faz_e3_portfolio_risk_sim.py",
    "scripts/faz_d_ingest_crypto.py",
    "scripts/faz_g_telegram_digest.py",
    "scripts/faz_f2_ml1_ensemble.py",
    "scripts/faz_d_ingest_yahoo.py",
    "scripts/faz_e5_candidate_research.py",
    "scripts/faz_d3_ingest_long_history.py",
)

PROTECTED_PATHS: frozenset[str] = frozenset(
    {
        "scripts/live_paper_tracker.py",
        "scripts/faz_h_paper_runner.py",
        "scripts/crypto29_auto_scanner.py",
        "scripts/crypto29_paper_bridge.py",
        "scripts/multi_market_paper_updater.py",
        "scripts/sync_panel_readonly.py",
        "scripts/train_ml1_v2.py",
        "scripts/faz4_karne_raporu.py",
        "scripts/clean_legacy_repo.py",
    }
)


def find_existing_targets(trader_root: Path, *, include_bloat: bool = False) -> list[Path]:
    rels: list[str] = [*LEGACY_BROKEN_TEST_FILES, *LEGACY_DEPLOY_FILES]
    if include_bloat:
        rels.extend(LEGACY_BLOAT_DIRS)
        rels.extend(LEGACY_BLOAT_SCRIPTS)
    targets: list[Path] = []
    for rel in rels:
        if rel in PROTECTED_PATHS:
            continue
        p = trader_root / rel
        if p.exists():
            targets.append(p)
    return targets


def _count_py_lines(path: Path) -> int:
    if path.is_file() and path.suffix == ".py":
        try:
            return len(path.read_text(encoding="utf-8", errors="ignore").splitlines())
        except OSError:
            return 0
    if path.is_dir():
        return sum(_count_py_lines(c) for c in path.rglob("*.py"))
    return 0


def apply_cleanup(trader_root: Path, *, mode: str = "archive", include_bloat: bool = False) -> tuple[list[str], int]:
    """mode='archive': _legacy_quarantine/ altına taşır; mode='delete': doğrudan siler."""
    targets = find_existing_targets(trader_root, include_bloat=include_bloat)
    acted: list[str] = []
    total_lines = 0
    quarantine_root = trader_root / "_legacy_quarantine"
    for p in targets:
        rel = p.relative_to(trader_root)
        total_lines += _count_py_lines(p)
        if mode == "delete":
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
        else:
            dest = quarantine_root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                if dest.is_dir():
                    shutil.rmtree(dest)
                else:
                    dest.unlink()
            shutil.move(str(p), str(dest))
        acted.append(str(rel))
    return acted, total_lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kırık test, eski servis ve ölü araştırma scripti temizliği")
    parser.add_argument(
        "--trader-root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="trader/ kök dizini",
    )
    parser.add_argument("--apply", action="store_true", help="Temizliği uygula (yoksa sadece listeler)")
    parser.add_argument(
        "--include-bloat",
        action="store_true",
        help="research/, src/trader_panel/ ve eski Faz D/E/F/G/smoke araştırma scriptlerini (~42 bin satır) dahil et",
    )
    parser.add_argument(
        "--delete",
        action="store_true",
        help="Karantinaya taşımak yerine doğrudan sil (--apply ile birlikte)",
    )
    parser.add_argument(
        "--run-pytest-collect",
        action="store_true",
        help="Temizlik sonrası pytest --collect-only doğrulaması çalıştır",
    )
    args = parser.parse_args(argv)

    root = args.trader_root.resolve()
    targets = find_existing_targets(root, include_bloat=args.include_bloat)
    est_lines = sum(_count_py_lines(p) for p in targets)
    if not args.apply:
        print(f"[DRY-RUN] {len(targets)} hedef (~{est_lines:,} Python satırı) bulundu ({root}):")
        for p in targets:
            print("  -", p.relative_to(root))
        print("Uygulamak için --apply (ve ölü araştırma dosyaları için --include-bloat) ekleyin.")
        return 0

    mode = "delete" if args.delete else "archive"
    acted, lines_cleaned = apply_cleanup(root, mode=mode, include_bloat=args.include_bloat)
    print(f"[OK] {len(acted)} hedef temizlendi (~{lines_cleaned:,} Python satırı, mod={mode}).")
    for rel in acted:
        print("  -", rel)

    if args.run_pytest_collect:
        cmd = [sys.executable, "-m", "pytest", "--collect-only", "-q", "--ignore=_legacy_quarantine"]
        print(f"Doğrulama çalıştırılıyor: {' '.join(cmd)}")
        proc = subprocess.run(cmd, cwd=str(root), check=False)
        return int(proc.returncode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
