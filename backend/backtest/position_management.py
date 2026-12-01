"""Global position controls; only declared or conventional quantity strategies participate."""
from decimal import Decimal

DEFAULT_POSITION_MANAGEMENT = {"enabled": False, "mode": "ratio", "buy_pct": "100", "sell_pct": "100", "quantity": "1000", "amount": "100000", "basis": "available"}

def normalize_position_management(value=None):
    if value is None:
        value = {}
    if not isinstance(value, dict) or set(value) - set(DEFAULT_POSITION_MANAGEMENT):
        raise ValueError("Invalid position management settings")
    result = {**DEFAULT_POSITION_MANAGEMENT, **value}
    if type(result["enabled"]) is not bool or result["mode"] not in ("ratio", "quantity", "amount") or result["basis"] not in ("available", "initial", "equity"):
        raise ValueError("Invalid position management mode")
    for key in ("buy_pct", "sell_pct", "quantity", "amount"):
        try:
            n = Decimal(str(result[key]))
        except Exception as exc:
            raise ValueError(f"Invalid {key}") from exc
        if not n.is_finite() or n <= 0 or (key.endswith("_pct") and n > 100) or (key == "quantity" and n != n.to_integral_value()):
            raise ValueError(f"Invalid {key}: {n}")
        result[key] = str(n)
    return result

def override_sides(definition):
    sides = definition.position_override_sides
    if sides is None:
        sides = ("buy", "sell") if any(p.key == "quantity" for p in definition.parameters) else ()
    if not isinstance(sides, tuple) or set(sides) - {"buy", "sell"}:
        raise ValueError("Invalid strategy position override declaration")
    return sides

def effective_controls(definition, value):
    config = normalize_position_management(value)
    sides = override_sides(definition) if config["enabled"] else ()
    mode = {"ratio": 1, "quantity": 2, "amount": 3}[config["mode"]]
    buy = float(Decimal(config["buy_pct"]) / 100) if "buy" in sides and mode == 1 else 0.0
    sell = float(Decimal(config["sell_pct"]) / 100) if "sell" in sides and mode == 1 else 0.0
    return dict(buy_cash_ratio=buy, sell_position_ratio=sell,
                sizing_mode=mode if sides else 0, sizing_buy="buy" in sides, sizing_sell="sell" in sides,
                sizing_value=float(config["quantity"] if mode == 2 else config["amount"]),
                sizing_basis={"available": 0, "initial": 1, "equity": 2}[config["basis"]])

def effective_ratios(definition, value):
    controls = effective_controls(definition, value)
    return controls["buy_cash_ratio"], controls["sell_position_ratio"]
