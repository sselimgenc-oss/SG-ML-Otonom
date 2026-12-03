"""Panel (pano) icin yapisal, salt okunur veri yardimcilari (docs/panel-spec.md §3, §10, §11).

Telegram bolum ureticilerinin (`section_ledger/budget`) yapisal karsiliklari: ayni formuller, ayni hata
kodlari, ama metin yerine dict doner. `telegram.py` ice aktarilmaz (o modul `trader_engine`i ceker; panel yalniz
dosya/DB sozlesmelerine bagli). Esdegerlik `tests/test_panel_equivalence.py` ile sinanir.

Panel yeni hesap yapmaz: sayilar defter/butce/saglik ciktisindan aynen gelir; yalniz toplama, siralama,
ilk-N kesme, zaman farki (bayatlik) ve cizim icin kumulatif seri yapilir. Hicbir kaynaga yazilmaz.
"""
from __future__ import annotations

import dataclasses
import json
import os
import re
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import budget as B
from . import ledger as L
from . import health as H
from .health import DEFAULT_CFG as HEALTH_CFG

UTC = timezone.utc
TR = timezone(timedelta(hours=3))        # Europe/Istanbul: sabit UTC+3 (DST yok), telegram.TR ile ayni
STALE_S = 120                            # telegram.STALE_S ile ayni (esitlik testle sinanir; telegram ice aktarilamaz)
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CLOSED_MAX = L.Ledger.LIST_CLOSED_MAX

# status.json'dan panele gecen alanlar (05 §8.2); baska alan gecmez
STATUS_FIELDS = ("mode", "dry_run", "kill", "kill_state", "entries_open", "entries_blocked_reason", "loop_at",
                 "started_at", "equity", "day_start_equity", "wallet", "counters", "param_version_id", "strategy",
                 "trigger_tf", "open_positions", "unrealized_pnl_usd", "mark_ts", "dayaniklilik", "equity_hwm")


class SectionError(Exception):
    """Kaynak okunamadi; `code` "veri yok: <kod>" olarak gosterilir (telegram.SectionError ile ayni kodlar)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def fmt_z(dt: datetime | None) -> str | None:
    return None if dt is None else dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def parse_z(s: Any) -> datetime | None:
    if not isinstance(s, str):
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def day_bounds_utc(day: str) -> tuple[datetime, datetime]:
    """Istanbul gunu [00:00, +1 gun) -> UTC (telegram._istanbul_day_bounds_utc ile ayni sinirlar)."""
    d0 = datetime.fromisoformat(day).replace(tzinfo=TR)
    return d0.astimezone(UTC), (d0 + timedelta(days=1)).astimezone(UTC)


def fmt_tsi(iso: str | None) -> str:
    d = parse_z(iso)
    return "—" if d is None else d.astimezone(TR).strftime("%Y-%m-%d %H:%M:%S") + " TSİ"


def today_tr(now: datetime) -> str:
    return now.astimezone(TR).strftime("%Y-%m-%d")


def daily_loss_rate(mode: Any = "paper") -> float:
    """Gunluk zarar orani: Telegram ile ayni tek kaynak (`tg_sade.limit_orani`: kagitta ayar dosyasi, canlida kilitli)."""
    from . import tg_sade as _TS  # noqa: PLC0415
    return _TS.limit_orani(None, mode)


def daily_loss_limit(day_start_equity: Any) -> float | None:
    """Gunluk zarar siniri = risk kilidi `daily_max_loss` x gun basi equity (sabit sayi yok)."""
    try:
        v = float(day_start_equity)
    except (TypeError, ValueError):
        return None
    return daily_loss_rate() * v if v > 0 else None


# ---------------------------------------------------------------------------------------------
# status.json (yalniz dosya): bayat / yok / bozuk => deger gosterilmez
# ---------------------------------------------------------------------------------------------
def read_status(path: str, now: datetime, stale_s: int = STALE_S, son_bilinen: bool = False) -> dict:
    """-> {"state": live|stale|missing|bad, "code", "loop_at", "age_s", "seviye", "data"}. `seviye`: tg_sade.bayat_seviyesi (taze / sari / kirmizi; esikler orada).
    `data` varsayilan olarak YALNIZ canliyken dolu (son bilinen degerler canli gibi dondurulmez). `son_bilinen=True`: bayatken de son bilinen degerler doner
    (state yine 'stale'; cagiran yas etiketiyle gosterir)."""
    from . import tg_sade as _TS  # noqa: PLC0415
    out: dict[str, Any] = {"state": "missing", "code": "status_yok", "loop_at": None, "age_s": None, "seviye": "kirmizi", "data": None}
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return out
    except OSError:
        return {**out, "state": "bad", "code": "status_okunamadi"}
    try:
        st = json.loads(raw)
        if not isinstance(st, dict):
            raise ValueError
    except ValueError:
        return {**out, "state": "bad", "code": "status_bozuk"}
    la = parse_z(st.get("loop_at"))
    if la is None:
        return {**out, "state": "bad", "code": "status_bozuk"}
    age = (now - la).total_seconds()
    out.update(loop_at=fmt_z(la), age_s=round(age, 1), seviye=_TS.bayat_seviyesi(age))
    gate = st.get("gate") if isinstance(st.get("gate"), Mapping) else {}
    data = {k: st.get(k) for k in STATUS_FIELDS}
    data["gate_code"] = gate.get("code")
    if age > stale_s:
        return {**out, "state": "stale", "code": "status_bayat", "data": data if son_bilinen else None}
    return {**out, "state": "live", "code": None, "data": data}


# ---------------------------------------------------------------------------------------------
# defter
# ---------------------------------------------------------------------------------------------
def open_ledger_ro(path: str, bot: str) -> L.Ledger:
    if not path or not Path(path).exists():
        raise SectionError("defter_yok")
    try:
        led = L.open_ledger(path, bot, create=False, read_only=True, migrate=False)
        led.pano_filtresi_ac()                                    # 01.12: kasa sifirlama sonrasi pano/rapor yalniz yeni donemi gosterir
        return led
    except Exception as e:  # noqa: BLE001
        if "readonly" in str(e).lower() and not Path(path + "-wal").exists():
            # WAL kipi + -wal/-shm yok (bot durmus) + dizin salt okunur: mode=ro acilamaz (spec §10 notu)
            raise SectionError("wal_yok_salt_okunur") from None
        raise SectionError(getattr(e, "code", None) or type(e).__name__) from None


def sum_pnl_r(trades: list) -> tuple[float, float]:
    return (sum(t.realized_pnl or 0.0 for t in trades), sum(t.r_multiple or 0.0 for t in trades))


def ledger_day(path: str, bot: str, day: str) -> tuple[list, list]:
    """(o gunun kapanan islemleri, tum acik islemler); telegram._ledger_day ile ayni kume."""
    led = open_ledger_ro(path, bot)
    try:
        a, b = day_bounds_utc(day)
        return led.list_closed_trades(a, b, CLOSED_MAX), led.list_open_trades()
    except SectionError:
        raise
    except Exception as e:  # noqa: BLE001
        raise SectionError(type(e).__name__) from None
    finally:
        led.close()


def day_summary(closed: list, opened: list, day_start_equity: Any = None) -> dict:
    pnl, r = sum_pnl_r(closed)
    return {"closed": len(closed), "pnl": pnl, "r": r,
            "win": sum(1 for t in closed if (t.realized_pnl or 0) > 0),
            "loss": sum(1 for t in closed if (t.realized_pnl or 0) <= 0),
            "open": len(opened), "daily_loss": max(0.0, -pnl), "daily_limit": daily_loss_limit(day_start_equity)}


def trade_dict(t: L.TradeRecord) -> dict:
    return {"trade_id": t.trade_id, "pair": t.pair, "side": t.side, "setup": t.setup, "leverage": t.leverage,
            "entry_ts": fmt_z(t.entry_ts), "exit_ts": fmt_z(t.exit_ts), "entry_price": t.entry_price,
            "exit_price": t.exit_price, "qty": t.qty, "planned_stop": t.planned_stop,
            "planned_risk": t.planned_risk, "fee_entry": t.fee_entry, "fee_exit": t.fee_exit,
            "realized_pnl": t.realized_pnl, "r_multiple": t.r_multiple, "exit_reason": t.exit_reason}


def decisions_summary(led: L.Ledger, day: str) -> dict:
    a, b = day_bounds_utc(day)
    rows = led.list_decisions(since_ts=a, until_ts=b, limit=CLOSED_MAX)
    reasons: dict[str, int] = {}
    for d in rows:
        if d.final_action == "skipped":
            k = d.skip_reason or "bilinmiyor"
            reasons[k] = reasons.get(k, 0) + 1
    return {"total": len(rows), "entered": sum(1 for d in rows if d.final_action == "entered"),
            "skipped": sum(1 for d in rows if d.final_action == "skipped"),
            "skip_reasons": dict(sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0])))}


def recent_closed(path: str, bot: str, limit: int = 200) -> list[dict]:
    led = open_ledger_ro(path, bot)
    try:
        return [trade_dict(t) for t in led.list_closed_trades(None, None, limit)]
    except Exception as e:  # noqa: BLE001
        raise SectionError(type(e).__name__) from None
    finally:
        led.close()


def ledger_view(path: str, bot: str, day: str, status_dse: Any, limit: int = 200, by_day: bool = False) -> dict:
    led = open_ledger_ro(path, bot)
    try:
        a, b = day_bounds_utc(day)
        day_closed = led.list_closed_trades(a, b, CLOSED_MAX)
        opened = led.list_open_trades()
        shown = day_closed[:limit] if by_day else led.list_closed_trades(None, None, limit)
        return {"day": day, "summary": day_summary(day_closed, opened, status_dse),
                "closed": [trade_dict(t) for t in shown], "open": [trade_dict(t) for t in opened],
                "decisions": decisions_summary(led, day)}
    except SectionError:
        raise
    except Exception as e:  # noqa: BLE001
        raise SectionError(type(e).__name__) from None
    finally:
        led.close()


def equity_curve(path: str, bot: str, start_equity: Any, limit: int = 5000, max_points: int = 400,
                 calendar_days: int = 42) -> dict:
    """Kapanan islemlerden (cikis zamanina gore) kumulatif seri. Baslangic yoksa seri 0'dan kumulatif K/Z olur
    (`base`="pnl"); yuzde dususler yalniz baslangic biliniyorsa verilir."""
    led = open_ledger_ro(path, bot)
    try:
        trades = led.list_closed_trades(None, None, limit)
    except Exception as e:  # noqa: BLE001
        raise SectionError(type(e).__name__) from None
    finally:
        led.close()
    truncated = len(trades) >= limit
    trades = [t for t in reversed(trades) if t.exit_ts is not None]
    try:
        start = float(start_equity) if start_equity is not None and float(start_equity) > 0 else None
    except (TypeError, ValueError):
        start = None
    base = start if start is not None else 0.0
    cum, peak = 0.0, base
    pts: list[list] = []
    daily: dict[str, list] = {}
    max_dd_abs = max_dd_pct = 0.0
    for t in trades:
        pnl = t.realized_pnl or 0.0
        cum += pnl
        eq = base + cum
        peak = max(peak, eq)
        dd_abs = eq - peak
        dd_pct = (eq / peak - 1.0) if (start is not None and peak > 0) else None
        max_dd_abs = min(max_dd_abs, dd_abs)
        if dd_pct is not None:
            max_dd_pct = min(max_dd_pct, dd_pct)
        pts.append([fmt_z(t.exit_ts), eq, dd_abs, dd_pct])
        d = daily.setdefault(t.exit_ts.astimezone(TR).strftime("%Y-%m-%d"), [0.0, 0.0, 0])
        d[0] += pnl
        d[1] += t.r_multiple or 0.0
        d[2] += 1
    if len(pts) > max_points:                       # yalniz cizim inceltmesi: son nokta korunur
        step = len(pts) / max_points
        pts = [pts[int(i * step)] for i in range(max_points - 1)] + [pts[-1]]
    cal = [{"day": k, "pnl": v[0], "r": v[1], "n": v[2]} for k, v in sorted(daily.items())]
    return {"base": "equity" if start is not None else "pnl", "start": start,
            "peak": peak if start is not None else None, "max_dd_pct": max_dd_pct if start is not None else None,
            "max_dd_abs": max_dd_abs, "total_closed": len(trades), "truncated": truncated,
            "points": pts, "daily": cal[-calendar_days:] if calendar_days else cal}


def risk_usage(path: str, bot: str, equity: Any, day_start_equity: Any, day: str, mode: Any = "paper",
               max_positions: Any = None) -> dict:
    """Acik risk / limitler: kipin ayar dosyasindaki oranlar x equity (motorla ayni); kullanilan = defterdeki planned_risk.
    Gunluk zarar = gun basi kasa - simdiki kasa (gerceklesmemis dahil; motor/Telegram ile ayni).
    `max_positions` (motor ayarindan; sabit sayi yok) sayiysa 5. satir: acik pozisyon sayisi / tavan (birim 'adet')."""
    closed, opened = ledger_day(path, bot, day)
    try:
        eq, dse = float(equity), float(day_start_equity)
    except (TypeError, ValueError):
        raise SectionError("equity_yok") from None
    used_open = sum(t.planned_risk or 0.0 for t in opened)
    long_r = sum(t.planned_risk or 0.0 for t in opened if t.side == "long")
    short_r = sum(t.planned_risk or 0.0 for t in opened if t.side == "short")
    from . import tg_sade as _TS  # noqa: PLC0415
    c = _TS.risk_ayari(None, mode)
    rows = [("Toplam açık risk", used_open, c.max_open_risk * eq, "$"),
            ("Long açık risk", long_r, c.max_same_dir_risk * eq, "$"),
            ("Short açık risk", short_r, c.max_same_dir_risk * eq, "$"),
            ("Günlük zarar", max(0.0, dse - eq), daily_loss_rate(mode) * dse, "$")]
    if isinstance(max_positions, int) and not isinstance(max_positions, bool) and max_positions > 0:
        rows.append(("Açık pozisyon sayısı", len(opened), max_positions, "adet"))
    return {"rows": [{"label": n, "used": u, "limit": lim, "pct": (u / lim * 100.0) if lim > 0 else None, "birim": b}
                     for n, u, lim, b in rows]}


# ---------------------------------------------------------------------------------------------
# butce / saglik / sistem
# ---------------------------------------------------------------------------------------------
def budget_view(budget_config: str) -> dict:
    """telegram.section_budget ile ayni cozum: yapilandirma -> db yolu (goreli ise config/'un ust dizinine gore)."""
    try:
        bc = B.load_config(budget_config)
        db = Path(bc.db_path)
        if not db.is_absolute():
            db = Path(budget_config).resolve().parent.parent / db
        bc = dataclasses.replace(bc, db_path=str(db))
    except Exception:  # noqa: BLE001
        raise SectionError("yapilandirma_gecersiz") from None
    if not db.exists():
        raise SectionError("depo_yok")
    st = B.BudgetGuard(bc, read_only=True).status()
    if not st.config_ok:
        raise SectionError("yapilandirma_gecersiz")
    if not st.store_ok:
        raise SectionError("depo_okunamadi")
    return {"day": st.day, "month": st.month, "month_used_usd": st.month_used_usd,
            "monthly_cap_usd": st.monthly_cap_usd, "month_state": st.month_state,
            "provider_blocked_until": st.provider_blocked_until, "prices_verified": st.prices_verified,
            "services": {k: {"used_usd": v.used_usd, "cap_usd": v.cap_usd, "pct": v.pct, "state": v.state,
                             "calls_today": v.calls_today} for k, v in st.services.items()}}


def health_view(state_path: str, now: datetime, stale_s: float) -> dict:
    """Yalniz health `state.json` (saglik-spec §5.3); health.evaluate calistirilmaz."""
    if not state_path:
        raise SectionError("saglik_yapilandirma_yok")
    try:
        raw = Path(state_path).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise SectionError("state_yok") from None
    except OSError:
        raise SectionError("state_okunamadi") from None
    try:
        st = json.loads(raw)
        if not isinstance(st, dict):
            raise ValueError
    except ValueError:
        raise SectionError("state_bozuk") from None
    lr = parse_z(st.get("last_run_at"))
    age = None if lr is None else round((now - lr).total_seconds(), 1)
    fps = st.get("fingerprints") if isinstance(st.get("fingerprints"), Mapping) else {}
    alerts = []
    for k, v in fps.items():
        v = v if isinstance(v, Mapping) else {}
        name, _, code = str(k).partition("|")
        alerts.append({"name": name, "code": code, "first_seen": v.get("first_seen"),
                       "consecutive": v.get("consecutive"), "alerted": bool(v.get("alerted")),
                       "level": v.get("level")})
    rc = st.get("restart_counts") if isinstance(st.get("restart_counts"), Mapping) else {}
    return {"overall": st.get("last_overall"), "last_run_at": fmt_z(lr), "age_s": age,
            "check_stale": age is None or age > stale_s, "alerts": alerts[:50],
            "restart_counts": {str(k): v for k, v in rc.items() if isinstance(v, (int, float))}}


def _meminfo() -> dict[str, int]:
    out: dict[str, int] = {}
    with open("/proc/meminfo", encoding="ascii") as f:
        for line in f:
            k, _, v = line.partition(":")
            if k in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
                out[k] = int(v.split()[0]) * 1024
    return out


def system_view(disk_path: str) -> dict:
    """/proc/meminfo + statvfs; bellek/takas/disk renk esikleri health modulunden."""
    c = HEALTH_CFG
    try:
        m = _meminfo()
        avail, tot = m["MemAvailable"], m["MemTotal"]
        sw_tot, sw_used = m["SwapTotal"], m["SwapTotal"] - m["SwapFree"]
    except (OSError, KeyError, ValueError):
        raise SectionError("meminfo_okunamadi") from None
    try:
        sv = os.statvfs(disk_path)
        free, dtot = sv.f_bavail * sv.f_frsize, sv.f_blocks * sv.f_frsize
    except OSError:
        free = dtot = None
    ratio = (sw_used / sw_tot) if sw_tot else 0.0
    lvl = lambda warn, crit: "kotu" if crit else ("uyari" if warn else "iyi")  # noqa: E731
    return {"mem_available": avail, "mem_total": tot,
            "mem_level": lvl(avail < H.PANEL_MEM_WARN_BYTES, avail < H.PANEL_MEM_CRIT_BYTES),
            "swap_total": sw_tot, "swap_used": sw_used,
            "swap_level": lvl(ratio >= H.PANEL_SWAP_WARN_RATIO, ratio >= H.PANEL_SWAP_CRIT_RATIO),
            "disk_free": free, "disk_total": dtot,
            "disk_level": None if free is None else lvl(free < c.disk_warn_bytes, free < c.disk_crit_bytes)}


# ---- DD-12 WP-17: öğrenme görünümü (kurulum karnesi, ML, seans/varlık kırılımı, haftalık özet, harcama) ----
