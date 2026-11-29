"""Exact integer arithmetic for the lenticular mixing model.

Every sampled cell averages a few paper positions that are either full black
ink or bare paper. For a channel with total sample weight ``W``, black-ink
weight sum ``s``, paper value ``p`` and ink value ``q`` the mixed value is

    p + (q - p) * s / W.

The result is only rounded after mixing, using the same banker's rounding
(round half to even) that ``round`` uses in :mod:`press.composite`. Keeping
the arithmetic in fractions means a cell sitting exactly on a half is judged
correctly without floating-point noise.
"""


def half_even_div(numerator, denominator):
    """Round ``numerator / denominator`` to the nearest integer, half to even.

    Both arguments are non-negative integers and ``denominator`` is positive.
    """
    quotient, remainder = divmod(numerator, denominator)
    double = remainder * 2
    if double < denominator:
        return quotient
    if double > denominator:
        return quotient + 1
    return quotient if quotient % 2 == 0 else quotient + 1


def round_mix(paper_value, ink_value, black_weight, total_weight):
    """Mixed, then rounded, channel value for a set of sampled positions."""
    numerator = paper_value * total_weight + (ink_value - paper_value) * black_weight
    return half_even_div(numerator, total_weight)


def allowed_black_weight(paper_value, ink_value, total_weight, target, tolerance):
    """Integer interval of black-ink weight sums that stays in tolerance.

    Returns ``(low, high)`` inclusive; an empty interval (``low > high``)
    means no binary assignment can satisfy this channel at all.
    """
    low, high = 0, total_weight
    while low <= total_weight and not (
        abs(round_mix(paper_value, ink_value, low, total_weight) - target) <= tolerance
    ):
        low += 1
    while high >= 0 and not (
        abs(round_mix(paper_value, ink_value, high, total_weight) - target) <= tolerance
    ):
        high -= 1
    if low > high:
        return low, high
    # The interior between two feasible integer weights is always feasible
    # because rounding produces a monotone sequence.
    return low, high
