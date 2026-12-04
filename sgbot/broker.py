"""PaperBroker: backtest ile AYNI plan/çıkış/maliyet kodu. LiveBroker kilitli stub."""
import os

from .backtest import NS15, check_exit, plan_trade
from .costs import net_r_detail
from .risk import size_scale


class PaperBroker:
    def __init__(self, cfg: dict, state: dict, fund: dict):
        self.cfg, self.s, self.fund = cfg, state, fund

    def submit(self, ctime: int, cands: list[dict]) -> None:
        """Sinyal kapanışında emir: sonraki barın open'ında, öncelik sırasıyla ilk GEÇERLİ aday dolar."""
        self.s["pending"] = {"ctime": int(ctime), "cands": cands}

    def on_bar(self, t: int, o: float, h: float, l: float, c: float) -> list[dict]:
        """Kapanmış 15m barı (açılış t, ns) işle; kapanan işlemleri döndür."""
        s, cfg, done = self.s, self.cfg, []
        pend = s["pending"]
        if pend and t >= pend["ctime"]:
            s["pending"] = None
            if t == pend["ctime"] and s["position"] is None:
                for cd in pend["cands"]:
                    pl = plan_trade(cfg, cd["tf"], cd["side"], o, cd["atr"], cd["stop"], cd["stop_mult"], cd["floor"])
                    if pl:
                        stop, risk, tgt, n = pl
                        s["position"] = dict(cd, entry_t=t, entry=o, stop=stop, risk=risk, tgt=tgt, last_t=t + (n - 1) * NS15)
                        break
        p = s["position"]
        if p:
            res = check_exit(p["side"], p["stop"], p["tgt"], o, h, l)
            if res is None and t >= p["last_t"]:
                res = (c, "time")
            if res:
                px, kind = res
                t_out = t + NS15
                r, r0, fin = net_r_detail(cfg, p["side"], p["entry"], px, p["risk"], kind, p["entry_t"], t_out, self.fund)
                sc = size_scale(cfg, p["entry"], p["stop"])
                r, r0 = r * sc, r0 * sc
                done.append(dict(entry_t=p["entry_t"], exit_t=t_out, side=p["side"], entry=p["entry"], stop=p["stop"], exit=px,
                                 kind=kind, risk=p["risk"], r=r, r_ex_funding=r0, funding_final=fin, tf=p["tf"], setup=p["setup"],
                                 ml_score=p.get("ml_score"), model_ver=p.get("model_ver", "none")))
                s["position"] = None
        return done


class LiveBroker:
    def __init__(self, *a, **k):
        raise NotImplementedError("canlı emir gönderimi yazılmadı (gate kapalı)")


def check_live(cfg: dict) -> None:
    """live.enabled=false veya GATE_PASSED dosyası yoksa canlı başlamaz."""
    gate = cfg.get("live", {}).get("gate_file", "GATE_PASSED")
    if not cfg.get("live", {}).get("enabled", False) or not os.path.exists(gate):
        raise SystemExit("live kapalı: live.enabled=false veya GATE_PASSED yok")
