"""Optional global position sizing. Undeclared fixed-share strategies are external.
Future autonomous strategies declare their allowed override sides in the registry.
Ratios are percentages of cash (buy, including fees) or held shares (sell).
"""
from decimal import Decimal

DEFAULT_POSITION_MANAGEMENT = {"enabled": False, "buy_pct": "100", "sell_pct": "100"}

def normalize_position_management(value=None):
    if value is None:
        value = DEFAULT_POSITION_MANAGEMENT
    if not isinstance(value, dict) or set(value) - set(DEFAULT_POSITION_MANAGEMENT):
        raise ValueError("Invalid position management settings")
    result = {**DEFAULT_POSITION_MANAGEMENT, **value}
    if type(result["enabled"]) is not bool:
        raise ValueError("Position override enabled must be boolean")
    for key in ("buy_pct", "sell_pct"):
        try:
            number = Decimal(str(result[key]))
        except Exception as exc:
            raise ValueError(f"Invalid {key}") from exc
        if not number.is_finite() or not 0 < number <= 100:
            raise ValueError(f"{key} must be greater than zero and at most 100")
        result[key] = str(number)
    return result

def effective_ratios(definition, value):
    config = normalize_position_management(value)
    if not config["enabled"]:
        return 0.0, 0.0
    sides = definition.position_override_sides
    if sides is None:
        sides = ("buy", "sell") if any(p.key == "quantity" for p in definition.parameters) else ()
    if not isinstance(sides, tuple) or set(sides) - {"buy", "sell"}:
        raise ValueError("Invalid strategy position override declaration")
    return tuple(float(Decimal(config[key + "_pct"]) / 100) if key in sides else 0.0 for key in ("buy", "sell"))
