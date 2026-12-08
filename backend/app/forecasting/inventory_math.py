"""Inventory optimisation formulas (specification section 7). Pure functions, fully unit-tested.

Assumptions (documented, simplified):
* Daily demand is approximately stationary over the demand window with standard deviation sigma_d.
* Supplier lead time L is fixed (no lead-time variability term).
* EOQ assumes stable annual demand, a fixed ordering cost and a fixed holding cost per unit per year.
"""
from __future__ import annotations

import math

from scipy.stats import norm


def z_score(service_level: float) -> float:
    """Standard-normal quantile for the cycle service level, e.g. 0.95 -> 1.645."""
    if not 0 < service_level < 1:
        raise ValueError("service level must be between 0 and 1")
    return float(norm.ppf(service_level))


def safety_stock(demand_std: float, lead_time_days: float, service_level: float) -> float:
    """SS = Z * sigma_d * sqrt(L)"""
    return max(0.0, z_score(service_level) * demand_std * math.sqrt(max(lead_time_days, 0)))


def reorder_point(avg_daily_demand: float, lead_time_days: float, ss: float) -> float:
    """ROP = D_daily * L + SS"""
    return max(0.0, avg_daily_demand * lead_time_days + ss)


def eoq(annual_demand: float, ordering_cost: float, holding_cost_per_unit: float) -> float | None:
    """EOQ = sqrt(2 D S / H); None when the inputs make the formula meaningless."""
    if annual_demand <= 0 or ordering_cost <= 0 or holding_cost_per_unit <= 0:
        return None
    return math.sqrt(2 * annual_demand * ordering_cost / holding_cost_per_unit)


def round_to_pack(qty: float, pack_size: int) -> float:
    """Round up to the next multiple of the pack size (whole units when pack size is 1)."""
    pack = max(1, int(pack_size))
    return float(math.ceil(qty / pack) * pack) if qty > 0 else 0.0


def suggested_order_quantity(forecast_demand_cover: float, ss: float, inventory_position: float, pack_size: int = 1) -> tuple[float, float]:
    """Q = max(0, TargetStock - InventoryPosition), TargetStock = forecast demand over (lead time + review period) + SS."""
    target = forecast_demand_cover + ss
    raw = max(0.0, target - inventory_position)
    return target, round_to_pack(raw, pack_size)


def recommend(*, avg_daily_demand: float, demand_std: float, lead_time_days: int, service_level: float, on_hand: float,
              incoming: float, review_period_days: int, forecast_daily: list[float] | None, pack_size: int = 1,
              purchase_cost: float = 0.0, ordering_cost: float = 0.0, holding_cost_rate: float = 0.0,
              safety_stock_override: float | None = None, reorder_point_override: float | None = None) -> dict:
    """Full replenishment recommendation with an explanation of every input."""
    ss = safety_stock(demand_std, lead_time_days, service_level) if safety_stock_override is None else float(safety_stock_override)
    rop = reorder_point(avg_daily_demand, lead_time_days, ss) if reorder_point_override is None else float(reorder_point_override)
    cover_days = lead_time_days + review_period_days
    if forecast_daily:
        fc = list(forecast_daily)
        if len(fc) < cover_days:                      # extend with the average of the forecast when the horizon is shorter
            fc += [sum(fc) / len(fc)] * (cover_days - len(fc))
        demand_lead = float(sum(fc[:lead_time_days]))
        demand_cover = float(sum(fc[:cover_days]))
        source = "model forecast"
    else:
        demand_lead = avg_daily_demand * lead_time_days
        demand_cover = avg_daily_demand * cover_days
        source = "average daily demand"
    ip = on_hand + incoming
    target, qty = suggested_order_quantity(demand_cover, ss, ip, pack_size)
    q_eoq = eoq(avg_daily_demand * 365, ordering_cost, holding_cost_rate * purchase_cost)
    if on_hand <= 0:
        status, priority = "stockout", 1
    elif ip <= rop:
        status, priority = "reorder", 2 if on_hand < demand_lead else 3
    else:
        status, priority = "ok", 5
    if status != "ok" and qty == 0:
        qty = round_to_pack(max(demand_cover - ip, pack_size), pack_size)   # position is covered by incoming stock; keep a minimal top-up only if still below target
    if status == "ok":
        qty = 0.0
    return {
        "status": status, "priority": priority, "safety_stock": round(ss, 2), "reorder_point": round(rop, 2),
        "inventory_position": ip, "forecast_demand_lead_time": round(demand_lead, 2), "forecast_demand_cover": round(demand_cover, 2),
        "target_stock": round(target, 2), "suggested_order_quantity": qty, "eoq": round(q_eoq, 1) if q_eoq else None,
        "forecast_source": source,
        "explanation": {
            "on_hand": on_hand, "incoming": incoming, "inventory_position": ip,
            "avg_daily_demand": round(avg_daily_demand, 3), "demand_std": round(demand_std, 3),
            "lead_time_days": lead_time_days, "review_period_days": review_period_days, "service_level": service_level,
            "z_score": round(z_score(service_level), 3),
            "safety_stock_formula": f"SS = Z x sigma_d x sqrt(L) = {z_score(service_level):.3f} x {demand_std:.2f} x sqrt({lead_time_days}) = {ss:.2f}"
                                     + (" (overridden on product)" if safety_stock_override is not None else ""),
            "reorder_point_formula": f"ROP = D x L + SS = {avg_daily_demand:.2f} x {lead_time_days} + {ss:.2f} = {rop:.2f}"
                                      + (" (overridden on product)" if reorder_point_override is not None else ""),
            "target_stock_formula": f"Target = demand over L+R ({cover_days} d, {source}) {demand_cover:.2f} + SS {ss:.2f} = {target:.2f}",
            "order_quantity_formula": f"Q = max(0, Target - IP) = max(0, {target:.2f} - {ip:g}) rounded up to pack of {pack_size} = {qty:g}",
            "eoq_formula": (f"EOQ = sqrt(2 x D x S / H) = sqrt(2 x {avg_daily_demand * 365:.0f} x {ordering_cost} / {holding_cost_rate * purchase_cost:.2f}) = {q_eoq:.1f}"
                            if q_eoq else "EOQ not available (zero demand, ordering cost or holding cost)"),
            "assumptions": ["stationary daily demand over the window", "fixed lead time", "EOQ: fixed ordering and holding cost, no quantity discounts",
                            "sales history is used as demand; stockout periods may understate true demand"],
        },
    }
