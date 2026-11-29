"""Plate registration, weighted mixing and tolerance checks.

The delivered plate is the *pre-registration* binary grid: 1 = full black ink,
0 = exposed paper. Shifting it by the work order offset gives the ink actually
landing on each paper cell. Ink moved beyond the paper edge has no effect and
positions the shift leaves empty are treated as exposed paper.
"""
from .workorder import WorkOrder


def register_plate(order, plate):
    """Return the post-registration ink grid on the paper (0/1 per cell)."""
    width, height = order.width, order.height
    if len(plate) != width * height:
        raise ValueError('Plate dimensions do not match the work order grid.')
    dx, dy = order.dx, order.dy
    inked = bytearray(width * height)
    # Paper cell (x, y) receives plate cell (x-dx, y-dy) when that lies on the plate.
    for y in range(height):
        py = y - dy
        if not 0 <= py < height:
            continue
        for x in range(width):
            px = x - dx
            if 0 <= px < width and plate[py * width + px]:
                inked[y * width + x] = 1
    return inked


def round_half_even(numerator, denominator):
    """Round numerator/denominator to the nearest integer, halves to even."""
    quotient, remainder = divmod(numerator, denominator)
    twice = remainder * 2
    if twice < denominator:
        return quotient
    if twice > denominator:
        return quotient + 1
    return quotient if quotient % 2 == 0 else quotient + 1


def cell_color(order, samples, inked, channel):
    """Weighted channel average for one target cell, rounded per proof rules."""
    paper, ink = order.paper[channel], order.ink[channel]
    numerator = denominator = 0
    for sample in samples:
        base = ink if inked[sample.y * order.width + sample.x] else paper
        numerator += sample.w * base
        denominator += sample.w
    return round_half_even(numerator, denominator)


def render_angle(order, angle, inked):
    """Observed flattened RGB plus per-cell tolerance results for one angle."""
    width, height = order.width, order.height
    observed = bytearray(width * height * 3)
    cells = []
    failures = 0
    maximum_gap = 0
    for index, samples in enumerate(angle.samples):
        triplet = tuple(cell_color(order, samples, inked, channel) for channel in range(3))
        observed[index * 3:index * 3 + 3] = bytes(triplet)
        target = angle.target[index * 3:index * 3 + 3]
        tolerance = angle.tolerance[index]
        deltas = tuple(abs(triplet[c] - target[c]) for c in range(3))
        ok = all(deltas[c] <= tolerance[c] for c in range(3))
        if not ok:
            failures += 1
        maximum_gap = max(maximum_gap, max(deltas[c] - tolerance[c] for c in range(3)))
        cells.append({'ok': ok, 'observed': list(triplet),
                      'target': list(target), 'tolerance': list(tolerance),
                      'delta': list(deltas)})
    return {'rgb': bytes(observed), 'cells': cells,
            'failures': failures, 'maximum_gap': maximum_gap}


def proof(order, plate):
    inked = register_plate(order, plate)
    return [render_angle(order, angle, inked) for angle in order.angles], inked


def _channel_bounds(order, channel, samples, target, tolerance):
    """Feasible black-weight interval for one channel.

    The rounded weighted average is monotone (rising or falling) in the black
    weight, so feasible weights always form one contiguous interval even when
    the ink happens to be lighter than the paper.
    """
    denominator = sum(sample.w for sample in samples)
    paper, ink = order.paper[channel], order.ink[channel]
    low_value, high_value = target - tolerance, target + tolerance
    values = [round_half_even(m * ink + (denominator - m) * paper, denominator)
              for m in range(denominator + 1)]
    allowed = [m for m, value in enumerate(values) if low_value <= value <= high_value]
    if not allowed:
        return 1, 0
    return allowed[0], allowed[-1]


def feasible_black_weight(order, angle, cell_index):
    """Integer interval [lo, hi] of summed black weight that passes tolerance.

    Empty interval is returned as (lo, hi) with lo > hi. Each channel's
    feasible weights form an interval, so the channel intersection stays an
    interval.
    """
    samples = angle.samples[cell_index]
    lo, hi = 0, sum(sample.w for sample in samples)
    for channel in range(3):
        channel_lo, channel_hi = _channel_bounds(
            order, channel, samples,
            angle.target[cell_index * 3 + channel],
            angle.tolerance[cell_index][channel])
        lo, hi = max(lo, channel_lo), min(hi, channel_hi)
        if lo > hi:
            return lo, hi
    return lo, hi
