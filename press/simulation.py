"""Roller ink carry-over simulation.

A wheel contact point carries four ink amounts (C, M, Y, K). For every card the
press passes, at each contact point:

1. Half (floored) of the ink on the wheel is deposited onto the paper.
2. The wheel then picks up half (floored) of the card's own registered ink at
   that point; the remainder on the wheel stays.
3. The deposited ink is composited with the card's own ink using the same
   paper/ink transmittance response as a clean proof. RGB is rounded last.
"""

from .composite import composite
from .density import transmittance
from .paper import PAPERS
from .separation import PLATES


NORMAL = 'normal'
REVERSED = 'reversed'
ORIENTATIONS = (NORMAL, REVERSED)
PLANE_COUNT = len(PLATES)


def reading_index(contact, orientation, width, height):
    """Map a fixed feed-coordinate contact to a reading-direction pixel."""
    fx, fy = contact
    if orientation == NORMAL:
        rx, ry = fx, fy
    else:
        rx, ry = width - 1 - fx, height - 1 - fy
    if 0 <= rx < width and 0 <= ry < height:
        return ry * width + rx
    return None


def fresh_wheel(contact_count):
    return (0,) * (contact_count * PLANE_COUNT)


def _contact_pixels(contacts, orientation, width, height):
    pixels = []
    for contact in contacts:
        pixel = reading_index(contact, orientation, width, height)
        if pixel is not None:
            pixels.append(pixel)
    return pixels


def advance_wheel(wheel, plates, pixels):
    """Deposit/pickup dynamics. Wheel state is a flat tuple of 4 values/point."""
    next_state = list(wheel)
    deposits = {}
    for slot, pixel in enumerate(pixels):
        base = slot * PLANE_COUNT
        dropped = [0] * PLANE_COUNT
        for plane in range(PLANE_COUNT):
            amount = next_state[base + plane] // 2
            dropped[plane] = amount
            next_state[base + plane] = next_state[base + plane] - amount + plates[plane][pixel] // 2
        if any(dropped):
            current = deposits.get(pixel)
            if current is None:
                deposits[pixel] = dropped
            else:
                deposits[pixel] = [
                    min(255, current[plane] + dropped[plane]) for plane in range(PLANE_COUNT)]
    return tuple(next_state), deposits


def _pixel_rgb(plates, pixel, paper, extra):
    rgb = [0, 0, 0]
    for channel, paper_value in enumerate(paper):
        value = paper_value
        for plane in range(PLANE_COUNT):
            value *= transmittance(plane, channel, plates[plane][pixel] + extra[plane])
        rgb[channel] = min(255, max(0, round(value)))
    return rgb


def evaluate_light(wheel, card, orientation, contacts):
    """Fast evaluation for planning: only contact pixels are composited."""
    paper = PAPERS[card.paper]
    pixels = _contact_pixels(contacts, orientation, card.width, card.height)
    wheel_after, deposits = advance_wheel(wheel, card.plates, pixels)
    tolerance = card.tolerance
    protected = card.protected_pixels if hasattr(card, 'protected_pixels') else _region_pixels(card)
    violations = []
    clean_at = {}
    actual_at = {}
    for pixel in pixels:
        extra = deposits.get(pixel)
        if extra is None:
            continue
        clean = _pixel_rgb(card.plates, pixel, paper, [0] * PLANE_COUNT)
        actual = _pixel_rgb(card.plates, pixel, paper, extra)
        clean_at[pixel] = clean
        actual_at[pixel] = actual
        if pixel in protected:
            deltas = [abs(actual[c] - clean[c]) for c in range(3)]
            if any(delta > tolerance for delta in deltas):
                violations.append({
                    'x': pixel % card.width,
                    'y': pixel // card.width,
                    'deltas': deltas,
                    'clean': clean,
                    'actual': actual,
                })
    return {
        'wheel': wheel_after,
        'deposits': deposits,
        'pixels': pixels,
        'violations': violations,
        'ok': not violations,
        'clean_at': clean_at,
        'actual_at': actual_at,
    }


def _region_pixels(card):
    targets = set()
    for x0, y0, x1, y1 in card.regions:
        for y in range(max(0, y0), min(card.height, y1 + 1)):
            base = y * card.width
            for x in range(max(0, x0), min(card.width, x1 + 1)):
                targets.add(base + x)
    return targets


def advance(wheel, plates, width, height, orientation, contacts, paper):
    """Full-card run used for report imagery."""
    pixels = _contact_pixels(contacts, orientation, width, height)
    wheel_after, deposits = advance_wheel(wheel, plates, pixels)
    pixel_count = width * height
    deposited = [None] * pixel_count
    for pixel, extra in deposits.items():
        deposited[pixel] = extra

    rgb_clean = composite(plates, paper)
    rgb_actual = bytearray(rgb_clean)
    for pixel, extra in deposits.items():
        base = pixel * 3
        rgb = _pixel_rgb(plates, pixel, paper, extra)
        rgb_actual[base:base + 3] = bytes(rgb)
    return wheel_after, deposited, rgb_clean, rgb_actual, set(pixels)


def evaluate(wheel, card, orientation, contacts):
    """Advance one card and return its full evaluation record."""
    paper = PAPERS[card.paper]
    wheel_after, deposited, clean, actual, touched = advance(
        wheel, card.plates, card.width, card.height, orientation, contacts, paper)
    violations = protected_violations(card, clean, actual, orientation, contacts)
    return {
        'wheel': wheel_after,
        'deposited': deposited,
        'clean': clean,
        'actual': actual,
        'touched': touched,
        'violations': violations,
        'ok': not violations,
    }


def protected_violations(card, clean, actual, orientation, contacts):
    """Return out-of-tolerance protected pixels (reading coordinates)."""
    if not card.regions or card.tolerance is None:
        return []
    targets = _region_pixels(card)
    reached = set(_contact_pixels(contacts, orientation, card.width, card.height))
    violations = []
    tolerance = card.tolerance
    for pixel in sorted(targets & reached):
        offset = pixel * 3
        deltas = [abs(actual[offset + c] - clean[offset + c]) for c in range(3)]
        if any(delta > tolerance for delta in deltas):
            violations.append({
                'x': pixel % card.width,
                'y': pixel // card.width,
                'deltas': deltas,
                'clean': [clean[offset], clean[offset + 1], clean[offset + 2]],
                'actual': [actual[offset], actual[offset + 1], actual[offset + 2]],
            })
    return violations


def run(cards, contacts, steps, clean_gaps=frozenset()):
    """Replay a full batch given per-card orientation/cleaning decisions.

    ``steps`` is a sequence of ``(orientation, clean_before)`` pairs in delivery
    order. Cleaning before card 0 is rejected because the press starts clean.
    """
    batch_clean_gaps = frozenset(clean_gaps)
    if len(steps) != len(cards):
        raise ValueError('One orientation and cleaning decision per card is required.')
    wheel = fresh_wheel(len(contacts))
    records = []
    for index, (card, (orientation, clean_before)) in enumerate(zip(cards, steps)):
        if orientation not in ORIENTATIONS:
            raise ValueError(f'Card {index + 1}: unknown loading orientation.')
        if orientation not in card.orientations:
            raise ValueError(f'Card {index + 1}: orientation is not allowed by the delivery order.')
        if clean_before:
            gap = index - 1
            if gap < 0 or gap not in batch_clean_gaps or gap not in card.clean_before_gaps:
                raise ValueError(f'Card {index + 1}: cleaning is not allowed in that gap.')
            wheel = fresh_wheel(len(contacts))
        record = evaluate(wheel, card, orientation, contacts)
        record['index'] = index
        record['orientation'] = orientation
        record['clean_before'] = bool(clean_before)
        wheel = record['wheel']
        records.append(record)
    return records
