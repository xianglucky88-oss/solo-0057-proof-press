from itertools import product

from .film_job import EPS
from .film_model import render_pixel


def loose_bounds(target, tolerance):
    """Channel values whose rounded result can still match the signed target."""
    return target - tolerance - 0.5 + EPS, target + tolerance + 0.5 - EPS


def white_interval(lo, hi, base, white):
    """White byte w (0–255) keeping base + (white-base)*w/255 inside [lo, hi]."""
    span = white - base
    if abs(span) < EPS:
        return (0, 255) if lo <= base <= hi else None
    lower = (lo - base) / span * 255
    upper = (hi - base) / span * 255
    if span < 0:
        lower, upper = upper, lower
    return max(0.0, lower), min(255.0, upper)


def intersect(intervals):
    lo = max(item[0] for item in intervals)
    hi = min(item[1] for item in intervals)
    return (lo, hi) if lo <= hi + EPS else None


def find_recipe(spec, job, luts):
    """Smallest-white feasible recipe on both substrates, else None.

    A recipe is (w, c, m, y, k) with the four color amounts restricted to the
    job's zero/one/two allowed levels and w any integer 0–255. The same recipe
    must land inside each substrate's signed per-channel tolerance.
    """
    choices = [job.levels[name] for name in ('C', 'M', 'Y', 'K')]
    substrates = ((job.base_a, spec.target_a, spec.tolerance_a),
                  (job.base_b, spec.target_b, spec.tolerance_b))
    best = None
    for combo in product(*choices):
        windows = []
        for base, target, tol in substrates:
            for channel in range(3):
                lo, hi = loose_bounds(target[channel], tol)
                factor = 1.0
                for plate, amount in enumerate(combo):
                    factor *= luts[plate][amount][channel]
                window = white_interval(lo / factor, hi / factor,
                                        base[channel], job.white[channel])
                if window is None:
                    break
                windows.append(window)
            else:
                continue
            windows = None
            break
        if windows is None:
            continue
        window = intersect(windows)
        if window is None:
            continue
        start = max(0, int(window[0] - EPS))
        end = min(255, int(window[1] + EPS))
        for white_amount in range(start, end + 1):
            amounts = (white_amount,) + combo
            if not fits(amounts, job.base_a, job.white, luts, spec.target_a, spec.tolerance_a):
                continue
            if not fits(amounts, job.base_b, job.white, luts, spec.target_b, spec.tolerance_b):
                continue
            candidate = (white_amount, combo)
            if best is None or (white_amount, combo) < (best[0], best[1]):
                best = candidate
            break
    if best is None:
        return None
    return (best[0],) + best[1]


def fits(amounts, base, white, luts, target, tolerance):
    produced = render_pixel(amounts, base, white, luts)
    return all(abs(produced[channel] - target[channel]) <= tolerance for channel in range(3))
