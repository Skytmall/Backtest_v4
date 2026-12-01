"""Independent parameter predicates for live and restored result rows."""
from decimal import Decimal, InvalidOperation
import json


def parameter_dict(value):
    if isinstance(value,dict): return value
    if isinstance(value,str):
        value=json.loads(value)
        if isinstance(value,dict): return value
    return {}


def matches_parameters(parameters, conditions):
    for key, raw in conditions.items():
        text=str(raw).strip()
        if not text: continue
        if key not in parameters or parameters[key] is None: return False
        actual=parameters[key]
        try:
            a,b=Decimal(str(actual)),Decimal(text)
            if not a.is_finite() or not b.is_finite() or a!=b: return False
        except (InvalidOperation, ValueError):
            if str(actual)!=text: return False
    return True


def parameter_sort(value):
    try:
        n=Decimal(str(value))
        if n.is_finite(): return (0,n)
    except (InvalidOperation, ValueError): pass
    return (1,str(value))
