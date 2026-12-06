import math

TAX_PER_LEG_ROUNDTRIP = 65.0  # ₹40 Groww brokerage + ~₹25 STT, exchange fees & GST

def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

def calc_pop(spot: float, breakeven: float, iv: float, dte: float, direction: str) -> float:
    t = max(dte, 0.25) / 365.0
    sigma = max(iv / 100.0, 0.05)
    d2 = (math.log(spot / max(breakeven, 1.0)) - 0.5 * (sigma ** 2) * t) / (sigma * math.sqrt(t))
    prob_above = norm_cdf(d2) * 100
    return round(prob_above if direction == "ABOVE" else (100 - prob_above), 1)

def skill_predict_selected_strike(index_name: str, spot: float, strike: float, opt_type: str, ltp: float, iv: float, lot: int, atr: float, dte: float = 3.0):
    """Predicts all key outcomes, Greeks, probabilities & chart levels when user taps any Option Chain strike."""
    opt_type = opt_type.upper()
    moneyness = spot - strike if opt_type == "CE" else strike - spot

    if moneyness > 50:
        status = "ITM (In-The-Money)"
        delta = 0.65 if opt_type == "CE" else -0.65
    elif abs(moneyness) <= 50:
        status = "ATM (At-The-Money)"
        delta = 0.50 if opt_type == "CE" else -0.50
    else:
        status = "OTM (Out-Of-The-Money)"
        delta = 0.32 if opt_type == "CE" else -0.32

    breakeven = round(strike + ltp, 1) if opt_type == "CE" else round(strike - ltp, 1)
    pop = calc_pop(spot, breakeven, iv, dte, "ABOVE" if opt_type == "CE" else "BELOW")

    daily_theta_pts = round((ltp * 0.14) / max(dte, 0.5), 1)
    daily_theta_rs = round(daily_theta_pts * lot)
    iv_crush_2pct_rs = round((ltp * 0.11) * lot)

    capital_req = round(ltp * lot)
    target_opt_price = round(ltp * 1.40, 1)
    sl_opt_price = round(ltp * 0.80, 1)
    net_target_rs = round(((target_opt_price - ltp) * lot) - TAX_PER_LEG_ROUNDTRIP)
    net_sl_rs = round(((ltp - sl_opt_price) * lot) + TAX_PER_LEG_ROUNDTRIP)

    spot_move_needed = round((target_opt_price - ltp) / max(abs(delta), 0.25), 1)
    spot_target = round(spot + spot_move_needed, 1) if opt_type == "CE" else round(spot - spot_move_needed, 1)
    spot_sl = round(spot - atr, 1) if opt_type == "CE" else round(spot + atr, 1)

    return {
        "contract": f"{index_name} {int(strike)} {opt_type}",
        "moneyness": status,
        "ltp": ltp,
        "lot_size": lot,
        "capital_needed": capital_req,
        "breakeven": breakeven,
        "pop": pop,
        "delta": delta,
        "daily_theta_loss_rs": daily_theta_rs,
        "iv_crush_2pct_loss_rs": iv_crush_2pct_rs,
        "option_target": target_opt_price,
        "option_sl": sl_opt_price,
        "net_profit_target_rs": net_target_rs,
        "net_loss_sl_rs": net_sl_rs,
        "chart_levels": {
            "direction": "BUY" if opt_type == "CE" else "SELL",
            "strike": f"{int(strike)} {opt_type}",
            "entry": round(spot, 1),
            "target": spot_target,
            "sl": spot_sl
        }
    }

def skill_simulate_strategies(market: dict, capital: float = 50000):
    """Simulates multi-leg combinations after taxes and ranks by risk-adjusted probability."""
    spot, step, lot, iv, dte, atr = market["spot"], market["step"], market["lot_size"], market["iv"], market["dte"], market["atr"]
    chain = market["chain_map"]
    atm = round(spot / step) * step
    otm_c, otm_p = atm + (2 * step), atm - (2 * step)

    ce = lambda k: chain.get(k, {}).get("CE", 115.0)
    pe = lambda k: chain.get(k, {}).get("PE", 112.0)

    strategies = []

    cost_ce = ce(atm) * lot
    strategies.append({
        "strategy": f"Long Call ({atm} CE)",
        "direction": "BUY",
        "strike_label": f"{atm} CE",
        "entry_price": ce(atm),
        "lot_size": lot,
        "capital_needed": round(cost_ce),
        "max_profit": round(cost_ce * 0.40 - TAX_PER_LEG_ROUNDTRIP),
        "max_loss": round(cost_ce * 0.20 + TAX_PER_LEG_ROUNDTRIP),
        "breakeven": f"Above {atm + ce(atm):.0f}",
        "pop": calc_pop(spot, atm + ce(atm), iv, dte, "ABOVE"),
        "rr_ratio": 2.0,
        "chart_levels": {"direction": "BUY", "strike": f"{atm} CE", "entry": round(spot, 1), "target": round(spot + 2*atr, 1), "sl": round(spot - atr, 1)}
    })

    cost_pe = pe(atm) * lot
    strategies.append({
        "strategy": f"Long Put ({atm} PE)",
        "direction": "SELL",
        "strike_label": f"{atm} PE",
        "entry_price": pe(atm),
        "lot_size": lot,
        "capital_needed": round(cost_pe),
        "max_profit": round(cost_pe * 0.40 - TAX_PER_LEG_ROUNDTRIP),
        "max_loss": round(cost_pe * 0.20 + TAX_PER_LEG_ROUNDTRIP),
        "breakeven": f"Below {atm - pe(atm):.0f}",
        "pop": calc_pop(spot, atm - pe(atm), iv, dte, "BELOW"),
        "rr_ratio": 2.0,
        "chart_levels": {"direction": "SELL", "strike": f"{atm} PE", "entry": round(spot, 1), "target": round(spot - 2*atr, 1), "sl": round(spot + atr, 1)}
    })

    debit_bear = max(pe(atm) - pe(otm_p), 12.0)
    prof_bear = max(((2 * step) - debit_bear) * lot - (2 * TAX_PER_LEG_ROUNDTRIP), 500)
    loss_bear = round(debit_bear * lot + (2 * TAX_PER_LEG_ROUNDTRIP))
    strategies.append({
        "strategy": f"Bear Put Spread ({atm}/{otm_p} PE)",
        "direction": "SELL",
        "strike_label": f"{atm}/{otm_p} PE",
        "entry_price": debit_bear,
        "lot_size": lot,
        "capital_needed": round(loss_bear + 15000),
        "max_profit": round(prof_bear),
        "max_loss": loss_bear,
        "breakeven": f"Below {atm - debit_bear:.0f}",
        "pop": calc_pop(spot, atm - debit_bear, iv, dte, "BELOW"),
        "rr_ratio": round(prof_bear / max(loss_bear, 1), 2),
        "chart_levels": {"direction": "SELL", "strike": f"{atm}/{otm_p} Spread", "entry": round(spot, 1), "target": round(spot - 2*atr, 1), "sl": round(spot + atr, 1)}
    })

    credit_fly = max((ce(atm) + pe(atm)) - (ce(otm_c) + pe(otm_p)), 18.0)
    prof_fly = max(credit_fly * lot - (4 * TAX_PER_LEG_ROUNDTRIP), 600)
    loss_fly = max(((2 * step) - credit_fly) * lot + (4 * TAX_PER_LEG_ROUNDTRIP), 1500)
    pop_fly = round(max(calc_pop(spot, atm + credit_fly, iv, dte, "BELOW") + calc_pop(spot, atm - credit_fly, iv, dte, "ABOVE") - 100, 38.0), 1)
    strategies.append({
        "strategy": f"9:20 Iron Fly ({atm} Straddle + Wings)",
        "direction": "BUY",
        "strike_label": f"{atm} Iron Fly",
        "entry_price": credit_fly,
        "lot_size": lot,
        "capital_needed": 65000,
        "max_profit": round(prof_fly),
        "max_loss": round(loss_fly),
        "breakeven": f"{atm - credit_fly:.0f} to {atm + credit_fly:.0f}",
        "pop": pop_fly,
        "rr_ratio": round(prof_fly / max(loss_fly, 1), 2),
        "chart_levels": {"direction": "BUY", "strike": f"{atm} Range", "entry": round(spot, 1), "target": round(atm + credit_fly, 1), "sl": round(atm - credit_fly, 1)}
    })

    affordable = [s for s in strategies if s["capital_needed"] <= capital] or strategies
    for s in affordable:
        s["sim_score"] = round((s["pop"] * 0.6) + (min(s["rr_ratio"], 3.0) * 15), 1)

    affordable.sort(key=lambda x: x["sim_score"], reverse=True)
    return affordable
