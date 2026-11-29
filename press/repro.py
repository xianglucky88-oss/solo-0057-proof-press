"""Reprint engine: placement, drag (slur), composite, verification and
single-plate remake solver for the return-job workbench.

Conventions
-----------
* A plate value is an 8-bit direct ink amount (0 = no ink, 255 = full ink).
* Plates land on the sheet at their mounted integer offset; anything moved
  outside the sheet contributes no ink.
* Drag at a paper cell equals the direct ink of the immediately upstream cell
  along the feed direction, times that ink's drag ratio, rounded to a byte.
* Direct and drag amounts of the same ink are coloured separately through the
  same ink response, i.e. their transmittances multiply.
* Rounding to byte levels happens only after the full composite is formed.
"""
from .density import INK_RESPONSE

PLATES = ('C', 'M', 'Y', 'K')
# Feed directions as (dx, dy) pointing toward the downstream paper cell.
DIRECTIONS = {
    'right': (1, 0),
    'left': (-1, 0),
    'down': (0, 1),
    'up': (0, -1),
}
EPS = 1e-9


def place_plate(plane, width, height, dx, dy):
    """Land a plate at its mounted position. Paper outside the sheet gets no ink."""
    result = bytearray(width * height)
    if dx == 0 and dy == 0:
        result[:] = plane
        return result
    left, right = max(0, dx), min(width, width + dx)
    if left >= right:
        return result
    for y in range(max(0, dy), min(height, height + dy)):
        target = y * width + left
        origin = (y - dy) * width + left - dx
        result[target:target + right - left] = plane[origin:origin + right - left]
    return result


def build_direct(planes, width, height, offsets):
    return [place_plate(planes[i], width, height, offsets[i][0], offsets[i][1])
            for i in range(4)]


def layer_factor(ink, direct_amount, drag_amount):
    """Transmittance product of the direct and drag layers of one ink."""
    response = INK_RESPONSE[ink]
    return tuple(
        (1 - response[channel] * direct_amount / 255)
        * (1 - response[channel] * drag_amount / 255)
        for channel in range(3))


def simulate(direct, ratios, width, height, direction, paper):
    """Composite the four inks. Returns RGB bytes, per-ink drag planes, totals."""
    dx, dy = DIRECTIONS[direction]
    drag = [bytearray(width * height) for _ in range(4)]
    totals = [0.0] * (width * height)
    rgb = bytearray(width * height * 3)
    for index in range(width * height):
        x, y = index % width, index // width
        up_x, up_y = x - dx, y - dy
        has_up = 0 <= up_x < width and 0 <= up_y < height
        up_index = up_y * width + up_x if has_up else -1
        factors = []
        total = 0.0
        for ink in range(4):
            d = direct[ink][index]
            g = round(direct[ink][up_index] * ratios[ink]) if has_up else 0
            drag[ink][index] = g
            total += (d + g) / 255
            factors.append(layer_factor(ink, d, g))
        totals[index] = total
        for channel, base in enumerate(paper):
            value = float(base)
            for factor in factors:
                value *= factor[channel]
            rgb[index * 3 + channel] = round(value)
    return rgb, drag, totals


def verify(direct, ratios, width, height, direction, paper, proof_rgb, ink_limit):
    """First pixel that fails the work order, or None when the run is acceptable."""
    rgb, _, totals = simulate(direct, ratios, width, height, direction, paper)
    for index in range(width * height):
        for channel in range(3):
            got, want = rgb[index * 3 + channel], proof_rgb[index * 3 + channel]
            if abs(got - want) > 1:
                return {'index': index, 'x': index % width, 'y': index // width,
                        'reason': 'color', 'channel': 'RGB'[channel],
                        'got': got, 'want': want}
        if totals[index] > ink_limit + EPS:
            return {'index': index, 'x': index % width, 'y': index // width,
                    'reason': 'ink', 'got': round(totals[index], 4),
                    'want': ink_limit}
    return None


def _fixed_context(direct, drag, fixed_inks, index):
    factors = [1.0, 1.0, 1.0]
    total = 0.0
    for ink in fixed_inks:
        layer = layer_factor(ink, direct[ink][index], drag[ink][index])
        for channel in range(3):
            factors[channel] *= layer[channel]
        total += (direct[ink][index] + drag[ink][index]) / 255
    return factors, total


def _interval_mask(low, high):
    """Bitmask with bits low..high set (inclusive, clamped to 0..255)."""
    low = max(0, min(256, low))
    high = max(-1, min(255, high))
    if low > high:
        return 0
    return ((1 << (high + 1)) - 1) & ~((1 << low) - 1)


def _direct_values_for_drag(remake, h, fixed, fixed_total, target, paper, ink_limit):
    """Bitmask of direct amounts g compatible with a fixed incoming drag h.

    Per channel the composite value is linear in g, so the ±1 grey-level band
    maps to a contiguous integer interval; intersecting the three channels and
    the total-ink ceiling gives a single interval of feasible g.
    """
    response = INK_RESPONSE[remake]
    low_g, high_g = 0, 255
    # Largest direct amount whose local total stays within the ceiling. This must
    # match verify(): fixed_total + (g + h)/255 <= ink_limit (with EPS tolerance).
    headroom = (ink_limit - fixed_total) * 255 - h
    if headroom < -EPS:
        return 0
    ink_ceiling = int(headroom + EPS)
    high_g = min(high_g, ink_ceiling)
    if high_g < 0:
        return 0
    for channel in range(3):
        # value(g) = paper * fixed * (1 - resp*h/255) * (1 - resp*g/255)
        base = paper[channel] * fixed[channel] * (1 - response[channel] * h / 255)
        resp = response[channel]
        if base <= EPS or resp <= EPS:
            if abs(round(base) - target[channel]) > 1:
                return 0
            continue
        # value decreases monotonically as g grows. Solve value in [t-1, t+1]
        # using the exact same rounding rule as the composite.
        lo, hi = 0, 256
        while lo < hi:  # smallest g with round(value(g)) <= target + 1
            mid = (lo + hi) // 2
            value = base * (1 - resp * mid / 255)
            if round(value) <= target[channel] + 1:
                hi = mid
            else:
                lo = mid + 1
        lower = lo
        lo, hi = -1, 255
        while lo < hi:  # largest g with round(value(g)) >= target - 1
            mid = (lo + hi + 1) // 2
            value = base * (1 - resp * mid / 255)
            if round(value) >= target[channel] - 1:
                lo = mid
            else:
                hi = mid - 1
        upper = lo
        low_g = max(low_g, lower)
        high_g = min(high_g, upper)
        if low_g > high_g:
            return 0
    return _interval_mask(low_g, high_g)


def _drag_mask(direct_mask, ratio):
    """Bitmask of drag values produced by the reachable upstream direct values."""
    result = 0
    mask = direct_mask
    while mask:
        bit = mask & -mask
        g = bit.bit_length() - 1
        result |= 1 << round(g * ratio)
        mask ^= bit
    return result


def _predecessor(direct_mask, needed_drag, ratio):
    """One reachable upstream direct value producing the needed drag amount."""
    mask = direct_mask
    while mask:
        bit = mask & -mask
        g = bit.bit_length() - 1
        if round(g * ratio) == needed_drag:
            return g
        mask ^= bit
    raise RuntimeError('Inconsistent remake chain.')


def _feed_lines(width, height, direction):
    dx, dy = DIRECTIONS[direction]
    if dx:
        reversed_line = dx < 0
        for y in range(height):
            xs = range(width - 1, -1, -1) if reversed_line else range(width)
            yield [y * width + x for x in xs]
    else:
        reversed_line = dy < 0
        for x in range(width):
            ys = range(height - 1, -1, -1) if reversed_line else range(height)
            yield [y * width + x for y in ys]


def remake_plate(planes, offsets, ratios, width, height, direction, paper,
                 proof_rgb, ink_limit):
    """Try remaking each of the four plates in turn; the new plate mounts at zero."""
    direct = build_direct(planes, width, height, offsets)
    _, drag, _ = simulate(direct, ratios, width, height, direction, paper)
    lines = list(_feed_lines(width, height, direction))

    for remake in range(4):
        fixed_inks = [ink for ink in range(4) if ink != remake]
        ratio = ratios[remake]
        new_plane = bytearray(width * height)
        first_block = None
        solved = True
        for line_number, cells in enumerate(lines):
            # State at step t: bitmask of feasible DIRECT values g_t of this ink.
            # Drag at cell t is round(g_{t-1} * ratio) from the upstream cell.
            # The virtual edge cell upstream of cell 0 carries direct value 0.
            reachable_direct = 1 << 0
            # parents[t] = (upstream direct mask, {g_t: chosen incoming drag h_t})
            parents = []
            blocked = None
            for step, index in enumerate(cells):
                fixed, fixed_total = _fixed_context(direct, drag, fixed_inks, index)
                target = proof_rgb[index * 3:index * 3 + 3]
                if step == 0:
                    drag_available = 1 << 0  # no upstream neighbour -> zero drag
                else:
                    drag_available = _drag_mask(reachable_direct, ratio)
                # Union, over every reachable incoming drag, of the direct
                # amounts that satisfy the local colour and ink-limit constraints.
                feasible_direct = 0
                chosen_h = {}
                drag_bits = drag_available
                while drag_bits:
                    bit = drag_bits & -drag_bits
                    h = bit.bit_length() - 1
                    g_mask = _direct_values_for_drag(
                        remake, h, fixed, fixed_total, target, paper, ink_limit)
                    new_bits = g_mask & ~feasible_direct
                    mark = new_bits
                    while mark:
                        g_bit = mark & -mark
                        chosen_h[g_bit.bit_length() - 1] = h
                        mark ^= g_bit
                    feasible_direct |= g_mask
                    drag_bits ^= bit
                if not feasible_direct:
                    up_index = cells[step - 1] if step else None
                    blocked = {
                        'plate': PLATES[remake],
                        'index': index, 'x': index % width, 'y': index // width,
                        'step': step, 'feed_line': line_number,
                        'direction': direction,
                        'upstream_x': (up_index % width) if up_index is not None else None,
                        'upstream_y': (up_index // width) if up_index is not None else None,
                        'reachable_drag_values': _mask_values(drag_available),
                        'reason': _block_reason(
                            remake, fixed, fixed_total, target, paper, ink_limit),
                    }
                    break
                parents.append((reachable_direct, chosen_h))
                reachable_direct = feasible_direct
            if blocked:
                if first_block is None or (blocked['y'], blocked['x']) < (
                        first_block['y'], first_block['x']):
                    first_block = blocked
                solved = False
                break
            # Backward reconstruction of this feed line.
            current = min(parents[-1][1])
            for step in range(len(cells) - 1, -1, -1):
                new_plane[cells[step]] = current
                if step:
                    needed_h = parents[step][1][current]
                    upstream_mask = parents[step][0]
                    current = _predecessor(upstream_mask, needed_h, ratio)
        if solved:
            return {'plate': PLATES[remake], 'plane': bytes(new_plane),
                    'direct': direct, 'drag': drag}
    return {'failed': True, 'block': first_block}


def _mask_values(mask):
    values = []
    while mask:
        bit = mask & -mask
        values.append(bit.bit_length() - 1)
        mask ^= bit
    return values


def _block_reason(remake, fixed, fixed_total, target, paper, ink_limit):
    """Distinguish a colour dead end from a total-ink dead end at this cell."""
    if _direct_values_for_drag(
            remake, 0, fixed, fixed_total, target, paper, ink_limit):
        # Locally feasible at zero drag; the break is that no reachable upstream
        # direct value produces the drag this cell needs.
        return 'chain'
    # Probe colour without the ink ceiling to isolate the cause.
    response = INK_RESPONSE[remake]
    for g in range(256):
        if all(abs(round(paper[channel] * fixed[channel]
                         * (1 - response[channel] * g / 255)) - target[channel]) <= 1
               for channel in range(3)):
            return 'ink_limit'
    return 'color'
