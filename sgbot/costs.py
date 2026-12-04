"""Maliyet: taker fee, slippage, funding. Hepsi net R'ye çevrilir (risk mesafesi başına)."""
from bisect import bisect_left

EIGHT_H = 8 * 3600 * 10**9


class FundSeries(dict):
    """{ns: oran} + sıralı anahtar önbelleği (bisect). Düz dict de kabul edilir (bkz. _keys)."""
    _sk = None


def _keys(fund: dict) -> list:
    if isinstance(fund, FundSeries):
        if fund._sk is None or len(fund._sk) != len(fund):
            fund._sk = sorted(fund)
        return fund._sk
    return sorted(fund)


def funding_per_unit(side: int, entry: float, t_in: int, t_out: int, fund: dict, default: float,
                     missing: str = "default") -> tuple[float, bool]:
    """(birim başına funding maliyeti, final). [t_in, t_out) içindeki GERÇEK funding kayıtlarının toplamı
    (long pozitif oranda öder, short alır; her sembolün kendi aralığı: BTC 8h, XAU/OIL 4h olabilir).
    Veri çıkışı kapsamıyorsa (en son kayıt < t_out: henüz yayınlanmamış) final=False ve:
    missing='default' -> eski davranış (8h ızgarası, eksik anlara `default` ALEYHE), 'exclude' -> 0. t* = ns."""
    ks = _keys(fund)
    if ks and ks[-1] >= t_out:
        a, b = bisect_left(ks, t_in), bisect_left(ks, t_out)
        return sum(side * fund[k] for k in ks[a:b]) * entry, True
    if missing == "exclude":
        return 0.0, False
    k = -(-t_in // EIGHT_H) * EIGHT_H
    tot = 0.0
    while k < t_out:
        r = fund.get(k)
        tot += default if r is None else side * r
        k += EIGHT_H
    return tot * entry, False


def net_r_detail(cfg: dict, side: int, entry: float, exit_px: float, risk: float, kind: str,
                 t_in: int, t_out: int, fund: dict, mult: float = 1.0) -> tuple[float, float, bool]:
    """(net R, funding hariç net R, funding_final)."""
    c = cfg["costs"]
    slip_in = c["slip"] * mult
    slip_out = (c["slip_stop"] if kind == "stop" else c["slip"]) * mult
    eff_in, eff_out = entry * (1 + side * slip_in), exit_px * (1 - side * slip_out)
    gross = side * (eff_out - eff_in)
    fees = c["taker"] * mult * (entry + exit_px)
    fu, final = funding_per_unit(side, entry, t_in, t_out, fund, c["funding_default_8h"], c.get("funding_missing", "default"))
    return (gross - fees - mult * fu) / risk, (gross - fees) / risk, final


def net_r(cfg: dict, side: int, entry: float, exit_px: float, risk: float, kind: str,
          t_in: int, t_out: int, fund: dict, mult: float = 1.0) -> float:
    """Net R = (brüt PnL - fee - funding) / risk; slippage fiyata aleyhe uygulanır. mult = maliyet çarpanı (stres)."""
    return net_r_detail(cfg, side, entry, exit_px, risk, kind, t_in, t_out, fund, mult)[0]
