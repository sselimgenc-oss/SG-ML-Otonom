"""Maliyet: taker fee, slippage, funding. Hepsi net R'ye çevrilir (risk mesafesi başına)."""
EIGHT_H = 8 * 3600 * 10**9


def funding_per_unit(side: int, entry: float, t_in: int, t_out: int, fund: dict, default: float) -> float:
    """[t_in, t_out) içindeki 8h funding anları için birim başına maliyet. Long pozitif oranda öder, short alır.
    Veri yoksa `default` ALEYHE (her iki yön de öder). t* = ns."""
    k = -(-t_in // EIGHT_H) * EIGHT_H
    tot = 0.0
    while k < t_out:
        r = fund.get(k)
        tot += default if r is None else side * r
        k += EIGHT_H
    return tot * entry


def net_r(cfg: dict, side: int, entry: float, exit_px: float, risk: float, kind: str,
          t_in: int, t_out: int, fund: dict, mult: float = 1.0) -> float:
    """Net R = (brüt PnL - fee - funding) / risk; slippage fiyata aleyhe uygulanır. mult = maliyet çarpanı (stres)."""
    c = cfg["costs"]
    slip_in = c["slip"] * mult
    slip_out = (c["slip_stop"] if kind == "stop" else c["slip"]) * mult
    eff_in, eff_out = entry * (1 + side * slip_in), exit_px * (1 - side * slip_out)
    gross = side * (eff_out - eff_in)
    fees = c["taker"] * mult * (entry + exit_px)
    # spot'ta funding yok (veri eksikliği varsayılanı da uygulanmaz)
    fund_c = 0.0 if cfg.get("market", "um") == "spot" else mult * funding_per_unit(side, entry, t_in, t_out, fund, c["funding_default_8h"])
    return (gross - fees - fund_c) / risk
