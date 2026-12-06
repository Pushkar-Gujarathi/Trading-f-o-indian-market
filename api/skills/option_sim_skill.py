import math

TAX_PER_LEG_ROUNDTRIP = 65.0  # Brokerage + STT, Exchange, SEBI & GST estimate per leg

MARGIN_ESTIMATE_BY_INDEX = {
    "NIFTY": 135000,
    "SENSEX": 115000,
    "BANKEX": 125000,
}


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def calc_pop(spot: float, breakeven: float, iv: float, dte: float, direction: str) -> float:
    t = max(dte, 0.1) / 365.0
    sigma = max(iv / 100.0, 0.05)
    d2 = (math.log(spot / breakeven) - 0.5 * (sigma ** 2) * t) / (sigma * math.sqrt(t))
    prob_above = norm_cdf(d2) * 100
    return round(prob_above if direction == "ABOVE" else (100 - prob_above), 1)


def skill_simulate_strategies(market: dict, capital: float = 50000):
    """Simulates multi-leg option combinations after taxes & computes spot reference levels."""
    index_name = market.get("index", "NIFTY").upper()
    spot = float(market["spot"])
    step = float(market["step"])
    lot = int(market["lot_size"])
    iv = float(market["iv"])
    dte = float(market["dte"])
    atr = float(market["atr"])
    chain = market["chain_map"]

    atm = round(spot / step) * step
    otm_c = atm + (2 * step)
    otm_p = atm - (2 * step)

    ce = lambda k: float(chain.get(k, {}).get("CE", 115.0))
    pe = lambda k: float(chain.get(k, {}).get("PE", 112.0))

    strategies = []

    # 1. Long ATM Call (Bullish Momentum Buying)
    cost_ce = ce(atm) * lot
    prof_ce = max(round(cost_ce * 0.40 - TAX_PER_LEG_ROUNDTRIP), 100)
    loss_ce = max(round(cost_ce * 0.20 + TAX_PER_LEG_ROUNDTRIP), 100)
    strategies.append({
        "strategy": f"Long Call ({atm} CE)",
        "direction": "BUY",
        "strike_label": f"{atm} CE",
        "capital_needed": round(cost_ce),
        "max_profit": prof_ce,
        "max_loss": loss_ce,
        "breakeven": f"Above {atm + ce(atm):.0f}",
        "pop": calc_pop(spot, atm + ce(atm), iv, dte, "ABOVE"),
        "rr_ratio": round(prof_ce / max(loss_ce, 1), 2),
        "level_basis": "SPOT_REFERENCE",
        "chart_levels": {
            "direction": "BUY",
            "strike": f"{atm} CE",
            "entry": round(spot, 1),
            "target": round(spot + (2.0 * atr), 1),
            "sl": round(spot - (1.0 * atr), 1),
        },
    })

    # 2. Long ATM Put (Bearish Momentum Buying)
    cost_pe = pe(atm) * lot
    prof_pe = max(round(cost_pe * 0.40 - TAX_PER_LEG_ROUNDTRIP), 100)
    loss_pe = max(round(cost_pe * 0.20 + TAX_PER_LEG_ROUNDTRIP), 100)
    strategies.append({
        "strategy": f"Long Put ({atm} PE)",
        "direction": "BUY",
        "strike_label": f"{atm} PE",
        "capital_needed": round(cost_pe),
        "max_profit": prof_pe,
        "max_loss": loss_pe,
        "breakeven": f"Below {atm - pe(atm):.0f}",
        "pop": calc_pop(spot, atm - pe(atm), iv, dte, "BELOW"),
        "rr_ratio": round(prof_pe / max(loss_pe, 1), 2),
        "level_basis": "SPOT_REFERENCE",
        "chart_levels": {
            "direction": "BUY",
            "strike": f"{atm} PE",
            "entry": round(spot, 1),
            "target": round(spot - (2.0 * atr), 1),
            "sl": round(spot + (1.0 * atr), 1),
        },
    })

    # 3. Bull Call Spread (2-Leg Hedged Buying)
    debit_bull = max(ce(atm) - ce(otm_c), 12.0)
    net_prof_bull = max(round(((2 * step) - debit_bull) * lot - (2 * TAX_PER_LEG_ROUNDTRIP)), 500)
    net_loss_bull = max(round(debit_bull * lot + (2 * TAX_PER_LEG_ROUNDTRIP)), 200)
    strategies.append({
        "strategy": f"Bull Call Spread ({atm}/{otm_c} CE)",
        "direction": "BUY",
        "strike_label": f"{atm}/{otm_c} CE",
        "capital_needed": round(net_loss_bull + 15000),
        "max_profit": net_prof_bull,
        "max_loss": net_loss_bull,
        "breakeven": f"Above {atm + debit_bull:.0f}",
        "pop": calc_pop(spot, atm + debit_bull, iv, dte, "ABOVE"),
        "rr_ratio": round(net_prof_bull / max(net_loss_bull, 1), 2),
        "level_basis": "SPOT_REFERENCE",
        "chart_levels": {
            "direction": "BUY",
            "strike": f"{atm}/{otm_c} Spread",
            "entry": round(spot, 1),
            "target": round(spot + (2.0 * atr), 1),
            "sl": round(spot - (1.0 * atr), 1),
        },
    })

    # 4. Hedged 9:20 Iron Fly (4-Leg Theta Decay)
    credit_fly = max((ce(atm) + pe(atm)) - (ce(otm_c) + pe(otm_p)), 18.0)
    net_prof_fly = max(round(credit_fly * lot - (4 * TAX_PER_LEG_ROUNDTRIP)), 600)
    net_loss_fly = max(round(((2 * step) - credit_fly) * lot + (4 * TAX_PER_LEG_ROUNDTRIP)), 1500)
    pop_fly = round(
        max(
            calc_pop(spot, atm + credit_fly, iv, dte, "BELOW")
            + calc_pop(spot, atm - credit_fly, iv, dte, "ABOVE")
            - 100.0,
            38.0,
        ),
        1,
    )
    fly_capital = MARGIN_ESTIMATE_BY_INDEX.get(index_name, 130000)
    strategies.append({
        "strategy": f"9:20 Iron Fly ({atm} Straddle + Wings)",
        "direction": "SELL",
        "strike_label": f"{atm} Iron Fly",
        "capital_needed": fly_capital,
        "max_profit": net_prof_fly,
        "max_loss": net_loss_fly,
        "breakeven": f"{atm - credit_fly:.0f} to {atm + credit_fly:.0f}",
        "pop": pop_fly,
        "rr_ratio": round(net_prof_fly / max(net_loss_fly, 1), 2),
        "level_basis": "RANGE_REFERENCE",
        "chart_levels": {
            "direction": "BUY",
            "strike": f"{atm} Range",
            "entry": round(spot, 1),
            "target": round(atm + credit_fly, 1),
            "sl": round(atm - credit_fly, 1),
        },
    })

    affordable = [s for s in strategies if s["capital_needed"] <= capital] or strategies
    for s in affordable:
        s["sim_score"] = round((s["pop"] * 0.6) + (min(s["rr_ratio"], 3.0) * 15), 1)

    affordable.sort(key=lambda x: x["sim_score"], reverse=True)
    return affordable
