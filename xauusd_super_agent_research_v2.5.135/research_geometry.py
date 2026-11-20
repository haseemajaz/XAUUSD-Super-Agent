"""Measured price geometry and weighted arithmetic; no trading approval."""
import math
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
import numpy as np
from research_statistics import finite_mean
from research_statistics import finite_number


def real_number(value,label="value"):
    if isinstance(value,(datetime,timedelta,np.datetime64,np.timedelta64,np.ndarray,complex,np.complexfloating,list,tuple,dict)):
        raise ValueError(label+" must be a real numeric scalar")
    return finite_number(value,label)


def midpoint(a, b):
    a = real_number(a, "midpoint endpoint")
    b = real_number(b, "midpoint endpoint")
    if min(a, b) <= 0:
        raise ValueError("Midpoint endpoints must be positive")
    # Exact operands avoid halving a one-subnormal difference to zero and
    # avoid double-rounding an unrepresentable intermediate midpoint.
    with localcontext() as context:
        context.prec=2000
        return float((Decimal.from_float(a)+Decimal.from_float(b))/2)


def range_position(price, low, high):
    """Unclipped measured position; a flat reference range has neutral position.

    Breakouts remain outside [0,1]. A flat historical reference does not define
    a distance unit; return 0.5 rather than fabricate an epsilon denominator.
    """
    price, low, high = (real_number(x, "range price") for x in (price, low, high))
    if min(price, low, high) <= 0 or high < low:
        raise ValueError("Invalid positive reference range")
    result = (price - low) / (high - low) if high > low else 0.5
    if not math.isfinite(result):
        raise ValueError("Range position exceeds finite arithmetic")
    return result


def weighted_mean(values, weights):
    """Exact-operand convex mean; signed values and nonnegative real weights."""
    values=[real_number(x,"weighted value") for x in values]
    weights=[real_number(x,"weight") for x in weights]
    if not values or len(values)!=len(weights) or min(weights)<0:
        raise ValueError("Weighted mean requires nonempty aligned values and nonnegative weights")
    if not any(weights):return finite_mean(values)
    with localcontext() as context:
        context.prec=3000+len(str(len(values)))
        pairs=[(Decimal.from_float(v),Decimal.from_float(w)) for v,w in zip(values,weights)]
        result=float(sum((v*w for v,w in pairs),Decimal(0))/sum((w for _,w in pairs),Decimal(0)))
    if not math.isfinite(result):raise ValueError("Weighted mean exceeds finite arithmetic")
    return result


def weighted_price_mean(prices, weights):
    """Finite positive weighted mean without overflowing price*volume products."""
    prices=[real_number(x,"price") for x in prices]
    if not prices or min(prices)<=0:raise ValueError("Weighted prices must be positive")
    value=weighted_mean(prices,weights)
    if value<=0:raise ValueError("Weighted mean exceeds price arithmetic")
    return value


def price_std(prices):
    """Population deviation of exact float operands; round only the result."""
    prices=[real_number(x,"price") for x in prices]
    if not prices or min(prices)<=0:raise ValueError("Standard deviation requires positive prices")
    # Center before converting the exact-operand mean back to binary64.
    # Otherwise two adjacent prices can have a rounded endpoint as the mean
    # and report sqrt(2) times their true population standard deviation.
    with localcontext() as context:
        context.prec=2000+len(str(len(prices)))
        values=[Decimal.from_float(x) for x in prices]
        mean=sum(values,Decimal(0))/len(values)
        variance=sum(((x-mean)**2 for x in values),Decimal(0))/len(values)
        result=float(variance.sqrt())
    if not math.isfinite(result):raise ValueError("Price deviation exceeds finite arithmetic")
    return result
