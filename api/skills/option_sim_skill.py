import math

TAX_PER_LEG_ROUNDTRIP = 65.0  # Brokerage (₹40) + STT, Exchange, SEBI & GST (~₹25)

def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

def calc_pop(spot: float, breakeven: float, iv: float, dte: float, direction: str) -> float:
    t = max(dte, 0.25) / 365.0
    sigma = max(iv / 100.0, 0.05)
    d2 = (math.log(spot / breakeven) - 0.5 * (sigma ** 2) * t) / (sigma * math.sqrt(t))
    prob_above = norm_cdf(d2) * 100
    return round(prob_above if direction == "ABOVE" else (100 - prob_above), 1)

def skill_simulate_strategies(market: dict, capital: float = 50000):
    """Simulates multi-leg option combinations after taxes & computes chart Entry/Target/SL."""
    spot = market["spot"]
    step = market["step"]
    lot = market["lot_size"]
    iv = market["iv"]
    dte = market["dte"]
    atr = market["atr"]
    chain = market["chain_map"]

    atm = round(spot / step) * step
    otm_c, otm_p = atm + (2 * step), atm - (2 * step)

    ce = lambda k: chain.get(k, {}).get("CE", 115.0)
    pe = lambda k: chain.get(k, {}).get("PE", 112.0)

    strategies = []

    # 1. Long ATM Call (Momentum Buying)
    cost_ce = ce(atm) * lot
    strategies.append({
        "strategy": f"Long Call ({atm} CE)",
        "direction": "BUY",
        "strike_label": f"{atm} CE",
        "capital_needed": round(cost_ce),
        "max_profit": f"Target +40% (Net ~₹{round(cost_ce*0.40 - TAX_PER_LEG_ROUNDTRIP)})",
        "max_loss": round(cost_ce * 0.20 + TAX_PER_LEG_ROUNDTRIP),
        "breakeven": f"Above {atm + ce(atm):.0f}",
        "pop": calc_pop(spot, atm + ce(atm), iv, dte, "ABOVE"),
        "rr_ratio": 2.0,
        "chart_levels": {
            "direction": "BUY",
            "strike": f"{atm} CE",
            "entry": round(spot, 1),
            "target": round(spot + (2.0 * atr), 1),
            "sl": round(spot - (1.0 * atr), 1)
        }
    })

    # 2. Long ATM Put (Bearish Momentum Buying)
    cost_pe = pe(atm) * lot
    strategies.append({
        "strategy": f"Long Put ({atm} PE)",
        "direction": "SELL",
        "strike_label": f"{atm} PE",
        "capital_needed": round(cost_pe),
        "max_profit": f"Target +40% (Net ~₹{round(cost_pe*0.40 - TAX_PER_LEG_ROUNDTRIP)})",
        "max_loss": round(cost_pe * 0.20 + TAX_PER_LEG_ROUNDTRIP),
        "breakeven": f"Below {atm - pe(atm):.0f}",
        "pop": calc_pop(spot, atm - pe(atm), iv, dte, "BELOW"),
        "rr_ratio": 2.0,
        "chart_levels": {
            "direction": "SELL",
            "strike": f"{atm} PE",
            "entry": round(spot, 1),
            "target": round(spot - (2.0 * atr), 1),
            "sl": round(spot + (1.0 * atr), 1)
        }
    })

    # 3. Bull Call Spread (2-Leg Hedged Buying)
    debit_bull = max(ce(atm) - ce(otm_c), 12.0)
    net_prof_bull = max(((2 * step) - debit_bull) * lot - (2 * TAX_PER_LEG_ROUNDTRIP), 500)
    net_loss_bull = round(debit_bull * lot + (2 * TAX_PER_LEG_ROUNDTRIP))
    strategies.append({
        "strategy": f"Bull Call Spread ({atm}/{otm_c} CE)",
        "direction": "BUY",
        "strike_label": f"{atm}/{otm_c} CE",
        "capital_needed": round(net_loss_bull + 15000),
        "max_profit": round(net_prof_bull),
        "max_loss": net_loss_bull,
        "breakeven": f"Above {atm + debit_bull:.0f}",
        "pop": calc_pop(spot, atm + debit_bull, iv, dte, "ABOVE"),
        "rr_ratio": round(net_prof_bull / max(net_loss_bull, 1), 2),
        "chart_levels": {
            "direction": "BUY",
            "strike": f"{atm}/{otm_c} Spread",
            "entry": round(spot, 1),
            "target": round(spot + (2.0 * atr), 1),
            "sl": round(spot - (1.0 * atr), 1)
        }
    })

    # 4. Hedged 9:20 Iron Fly (4-Leg Theta Decay)
    credit_fly = max((ce(atm) + pe(atm)) - (ce(otm_c) + pe(otm_p)), 18.0)
    net_prof_fly = max(credit_fly * lot - (4 * TAX_PER_LEG_ROUNDTRIP), 600)
    net_loss_fly = max(((2 * step) - credit_fly) * lot + (4 * TAX_PER_LEG_ROUNDTRIP), 1500)
    pop_fly = round(max(
        calc_pop(spot, atm + credit_fly, iv, dte, "BELOW") +
        calc_pop(spot, atm - credit_fly, iv, dte, "ABOVE") - 100, 38.0
    ), 1)
    strategies.append({
        "strategy": f"9:20 Iron Fly ({atm} Straddle + Wings)",
        "direction": "BUY",
        "strike_label": f"{atm} Iron Fly",
        "capital_needed": 65000,
        "max_profit": round(net_prof_fly),
        "max_loss": round(net_loss_fly),
        "breakeven": f"{atm - credit_fly:.0f} to {atm + credit_fly:.0f}",
        "pop": pop_fly,
        "rr_ratio": round(net_prof_fly / max(net_loss_fly, 1), 2),
        "chart_levels": {
            "direction": "BUY",
            "strike": f"{atm} Range",
            "entry": round(spot, 1),
            "target": round(atm + credit_fly, 1),
            "sl": round(atm - credit_fly, 1)
        }
    })

    affordable = [s for s in strategies if s["capital_needed"] <= capital] or strategies
    for s in affordable:
        s["sim_score"] = round((s["pop"] * 0.6) + (min(s["rr_ratio"], 3.0) * 15), 1)

    affordable.sort(key=lambda x: x["sim_score"], reverse=True)
    return affordable
