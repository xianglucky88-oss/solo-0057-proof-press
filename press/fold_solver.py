"""Exact retouch solver for the fold-over window work order.

Only the back side may be retouched, and only inside the work order's patch
region; every back dot outside the patch and every front dot is preserved cell
by cell.  Each back pixel is described by a 4-bit combo (one bit per C/M/Y/K
plate).  For a chosen paper stock every combo maps to exactly one rounded RGB
colour, so a window pixel admits a fixed set of combos that match the sign-off
sample within the per-channel tolerance, and a glue pixel admits only the empty
combo.  Window and glue constraints on overlapping pixels both apply.

The objective is lexicographic: first the fewest back plates that actually
change (a plate "needs re-imaging" when at least one of its dots changes), then
the fewest changed dots.  Enumerating plate subsets by increasing size pins the
first criterion exactly.  For a fixed subset each constrained pixel is
independent, so taking its cheapest admissible combo pins the second criterion
exactly.  Ties are broken arbitrarily.
"""

from itertools import combinations

from .density import INK_RESPONSE

PLATE_NAMES = ('C', 'M', 'Y', 'K')
EMPTY_COMBO = 0
ALL_PLATES = 0b1111            # every plate may change
ALL_COMBOS = (1 << 16) - 1    # every combo is admissible


def palette(paper):
    """Rounded RGB for every 4-bit ink combo on ``paper`` (matches composite)."""
    colours = []
    for combo in range(16):
        rgb = []
        for channel, base in enumerate(paper):
            value = base
            for plate in range(4):
                if combo >> plate & 1:
                    value *= 1 - INK_RESPONSE[plate][channel]
            rgb.append(round(value))
        colours.append(tuple(rgb))
    return colours


def matches(colours, target, tolerance):
    """Bit mask of combos whose rounded RGB is within ``tolerance``."""
    mask = 0
    for combo, rgb in enumerate(colours):
        if all(abs(rgb[channel] - target[channel]) <= tolerance[channel]
               for channel in range(3)):
            mask |= 1 << combo
    return mask


def combo_at(plates, index):
    """4-bit combo of one pixel across the four binary plates."""
    combo = 0
    for plate in range(4):
        if plates[plate][index] >= 128:
            combo |= 1 << plate
    return combo


def base_combos(plates):
    combos = [0] * len(plates[0])
    for plate in range(4):
        plane = plates[plate]
        for index, value in enumerate(plane):
            if value >= 128:
                combos[index] |= 1 << plate
    return combos


def popcount(value):
    return bin(value).count('1')


def patch_mask(rects, width, height):
    mask = bytearray(width * height)
    for rect in rects:
        left, top = max(0, rect.x), max(0, rect.y)
        right, bottom = min(width, rect.right), min(height, rect.bottom)
        for y in range(top, bottom):
            start = y * width
            for x in range(left, right):
                mask[start + x] = 1
    return mask


def cheapest(mask, base, allowed_plates, cache):
    """Lowest-dot combo in ``mask`` that only changes ``allowed_plates``."""
    key = (mask, base, allowed_plates)
    if key in cache:
        return cache[key]
    outside = ALL_PLATES ^ allowed_plates
    best = None
    remaining = mask
    while remaining:
        low = remaining & -remaining
        combo = low.bit_length() - 1
        remaining -= low
        difference = combo ^ base
        if difference & outside:
            continue
        cost = popcount(difference)
        if best is None or cost < best[0]:
            best = (cost, combo)
    cache[key] = best
    return best


def optimise(allowed, base, patch, width):
    """Minimise changed plates then changed dots over the constrained pixels.

    Returns ``(choices, dot_cost, plate_subset)`` where ``choices`` maps every
    constrained pixel index to its chosen combo.  The caller has already
    established that no allowed mask is empty and no frozen pixel is violated,
    so the full-plate subset is always feasible.
    """
    addressed = sorted(allowed)
    cache = {}
    best = None
    for size in range(5):
        for subset in combinations(range(4), size):
            allowed_plates = sum(1 << plate for plate in subset)
            choices = {}
            cost = 0
            feasible = True
            for index in addressed:
                base_combo = base[index]
                if not patch[index]:
                    choices[index] = base_combo
                    continue
                pick = cheapest(allowed[index], base_combo, allowed_plates, cache)
                if pick is None:
                    feasible = False
                    break
                cost += pick[0]
                choices[index] = pick[1]
            if feasible and (best is None or cost < best[1]):
                best = (choices, cost, subset)
        if best is not None:
            return best
    return None


def failures_from_masks(allowed, base, patch, tracker):
    """Explain every pixel whose allowed set is empty or whose base is frozen.

    Each failure is attributed back to the condition and the window/glue
    rectangle that produced it, carrying both the rectangle landing on the
    left panel and the backing pixel it would need.
    """
    problems = []
    for index in sorted(tracker):
        if patch[index] and allowed[index] != 0:
            continue
        if allowed[index] == 0:
            reason = 'no-match'
        elif not patch[index] and not (allowed[index] >> base[index]) & 1:
            reason = 'outside-patch'
        else:
            continue
        for entry in tracker[index]:
            problem = dict(entry)
            problem['reason'] = reason
            problems.append(problem)
    problems.sort(key=lambda item: (item['condition'], item['item'],
                                     -1 if item.get('glueIndex') is None
                                    else item['glueIndex'], item['landing']))
    return problems


def apply(back, choices, width):
    """Write chosen combos back into the registered back plates."""
    plates = set()
    dots = 0
    changed_cells = []
    for index in sorted(choices):
        combo = choices[index]
        current = 0
        for plate in range(4):
            if back[plate][index] >= 128:
                current |= 1 << plate
        difference = current ^ combo
        if not difference:
            continue
        dots += popcount(difference)
        for plate in range(4):
            back[plate][index] = 255 if combo >> plate & 1 else 0
            if difference >> plate & 1:
                plates.add(plate)
        changed_cells.append([index % width, index // width, combo])
    return {
        'plates': [PLATE_NAMES[plate] for plate in sorted(plates)],
        'plateIndexes': sorted(plates),
        'dots': dots,
        'cells': changed_cells,
    }
