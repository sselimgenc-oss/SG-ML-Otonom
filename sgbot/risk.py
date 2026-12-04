"""Pozisyon boyutu + kill switch (fail-closed)."""
import pandas as pd


def size(cfg: dict, equity: float, entry: float, stop: float) -> float:
    """qty = risk / |giriş-stop|; nominal <= max_nominal_x * özsermaye ise kırp."""
    r = cfg["risk"]
    qty = r["risk_frac"] * equity / abs(entry - stop)
    return min(qty, r["max_nominal_x"] * equity / entry)


def size_scale(cfg: dict, entry: float, stop: float) -> float:
    """Kırpma çarpanı (<=1); özsermayeden bağımsız. Net R bununla çarpılır."""
    r = cfg["risk"]
    unc = r["risk_frac"] / abs(entry - stop)
    return min(1.0, r["max_nominal_x"] / entry / unc)


# ---- kill switch (fail-closed): her döngüde, veri durumundan bağımsız ----
def allow_entry(cfg: dict, s: dict, now_ns: int, last_close_ns: int | None, tf_ns: int, kill_exists: bool):
    """(izin, nedenler). Yeni giriş yasağı; açık pozisyonun stop/hedefi her durumda korunur."""
    r, why = cfg["risk"], []
    if kill_exists:
        why.append("KILL")
    if s.get("halted"):
        why.append("halted:" + s["halted"])
    day = pd.Timestamp(now_ns, tz="UTC").strftime("%Y-%m-%d")  # PLAN §11.1: kilit UTC günü değişince sıfırlanır
    ev = r.get("evidence_ledger", False)  # PLAN §14.1: kanıt defterinde DD/günlük zarar kilidi YOK (backtest'te de yok)
    new_day = s.get("day") is not None and s["day"] != day
    if not ev and not new_day and s.get("day_r", 0.0) <= -r["daily_loss_r"]:
        why.append("daily_loss")
    if not ev and s.get("peak_r", 0.0) - s.get("eq_r", 0.0) >= r["max_dd_r"]:
        why.append("max_dd")
    if last_close_ns is None or now_ns - last_close_ns > r["stale_tf_mult"] * tf_ns:  # veri yoksa da bayat say
        why.append("stale")
    return (not why), why


def on_cycle(cfg: dict, s: dict, ok: bool) -> None:
    """Ardışık hata sayacı yalnız `error_reset_ok` ardışık başarılı döngüden sonra sıfırlanır."""
    r = cfg["risk"]
    if ok:
        s["err_consec"] = 0
        s["ok_streak"] += 1
        if s["ok_streak"] >= r["error_reset_ok"]:
            s["errors"] = 0
    else:
        s["errors"] += 1
        s["err_consec"] = s.get("err_consec", 0) + 1
        s["ok_streak"] = 0
        if s["errors"] >= r["max_errors"]:
            s["halted"] = "errors"


def record_pnl(cfg: dict, s: dict, r_net: float, day: str) -> None:
    if s["day"] != day:
        s["day"], s["day_r"] = day, 0.0
    s["day_r"] += r_net
    s["eq_r"] += r_net
    s["peak_r"] = max(s["peak_r"], s["eq_r"])
    s["n_trades"] += 1
    if not cfg["risk"].get("evidence_ledger", False) and s["peak_r"] - s["eq_r"] >= cfg["risk"]["max_dd_r"]:
        s["halted"] = "dd"


def reset(s: dict) -> None:
    """Elle kaldırma (`run.py reset`): DD/hata durması temizlenir, tepe noktası mevcut özsermayeye çekilir."""
    s.update(halted=None, errors=0, ok_streak=0, peak_r=s["eq_r"], day_r=0.0)
