"""Rectangular ink-limiting zones drawn on the registered sheet.

A zone marks a rectangle in paper (post-registration) coordinates where the
four-plate total ink must stay below a cap. Fine-type rectangles inside the
zone protect every ink they actually print: those values, and the whole K
plate inside the zone, keep their real amounts. Only chromatic inks outside
fine-type points are compressed, preserving their mutual ratio within
grayscale (byte) precision.
"""

from dataclasses import dataclass

from .flow import Dinic

PLATE_COUNT = 4
CHROMATIC = (0, 1, 2)
FULL_INK = 255


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    width: int
    height: int

    @property
    def area(self):
        return self.width * self.height

    def contains(self, x, y):
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


@dataclass(frozen=True)
class Zone:
    rect: Rect
    cap: float
    fine: tuple

    @property
    def cap_bytes(self):
        return self.cap * FULL_INK


def _parse_rect(document, width, height, name):
    if not isinstance(document, (list, tuple)) or len(document) != 4:
        raise ValueError(f'{name} must be four integers [x, y, width, height].')
    if any(type(value) is not int for value in document):
        raise ValueError(f'{name} must use integer pixel coordinates.')
    x, y, rect_width, rect_height = document
    if rect_width < 1 or rect_height < 1:
        raise ValueError(f'{name} must have positive width and height.')
    if not (0 <= x and 0 <= y and x + rect_width <= width
            and y + rect_height <= height):
        raise ValueError(f'{name} must lie inside the image bounds.')
    return Rect(x, y, rect_width, rect_height)


def parse_zone(document, width, height):
    if document is None:
        return None
    if not isinstance(document, dict):
        raise ValueError('Ink zone must be an object.')
    rect = _parse_rect(document.get('rect'), width, height, 'Ink zone rect')
    cap_value = document.get('cap', 260)
    if type(cap_value) not in (int, float) or not 100 <= cap_value <= 400:
        raise ValueError('Ink zone cap must be a percentage between 100 and 400.')
    fine_document = document.get('fine', [])
    if not isinstance(fine_document, list) or not fine_document:
        raise ValueError('Mark at least one fine-type rectangle inside the ink zone.')
    fine = tuple(_parse_rect(item, width, height, 'Fine-type rect')
                 for item in fine_document)
    for item in fine:
        if not (rect.x <= item.x and rect.y <= item.y
                and item.x + item.width <= rect.x + rect.width
                and item.y + item.height <= rect.y + rect.height):
            raise ValueError('Fine-type rectangles must lie inside the ink zone.')
    return Zone(rect, cap_value / 100, tuple(fine))


def build_masks(zone, width, height):
    zone_mask = bytearray(width * height)
    fine_mask = bytearray(width * height)
    rect = zone.rect
    for y in range(rect.y, rect.y + rect.height):
        base = y * width + rect.x
        zone_mask[base:base + rect.width] = b'\x01' * rect.width
    for item in zone.fine:
        for y in range(item.y, item.y + item.height):
            base = y * width + item.x
            fine_mask[base:base + item.width] = b'\x01' * item.width
    return zone_mask, fine_mask


def zone_indices(zone, width):
    rect = zone.rect
    for y in range(rect.y, rect.y + rect.height):
        start = y * width + rect.x
        for index in range(start, start + rect.width):
            yield index


def _point_xy(index, width):
    return divmod(index, width)


def _violation_message(index, width, total, cap_value, fine):
    x, y = _point_xy(index, width)
    role = 'fine-type pixel' if fine else 'K pixel'
    return (f'Ink limit impossible at paper point ({x}, {y}): the preserved {role} '
            f'already carries {total / FULL_INK * 100:.0f}% of ink, above the '
            f'{cap_value * 100:.0f}% zone cap. Refusing the limited plates.')


def apply_continuous_zone(registered_raw, zone, width, height):
    """Limit continuous (grayscale) plates inside the zone, in paper space.

    Fine-type points keep all four actual amounts and are rejected if their
    preserved ink already exceeds the cap. Other points keep K exactly and
    compress the chromatic plates with a common scale, then byte-trim so no
    point exceeds the cap.
    """
    zone_mask, fine_mask = build_masks(zone, width, height)
    limited = [bytearray(plane) for plane in registered_raw]
    cap_bytes = zone.cap_bytes
    for index in zone_indices(zone, width):
        amounts = [plane[index] for plane in registered_raw]
        total = sum(amounts)
        if total <= cap_bytes + 1e-9:
            continue
        if fine_mask[index]:
            raise ValueError(_violation_message(index, width, total, zone.cap, True))
        black = amounts[3]
        if black > cap_bytes + 1e-9:
            raise ValueError(_violation_message(index, width, black, zone.cap, False))
        chromatic = amounts[:3]
        chromatic_total = sum(chromatic)
        if chromatic_total == 0:
            continue
        scale = (cap_bytes - black) / chromatic_total
        for plate in CHROMATIC:
            limited[plate][index] = round(chromatic[plate] * scale)
    # Rounding can leave a point a byte or two over the cap; trim the largest
    # chromatic byte. K and fine-type points are never trimmed.
    for index in zone_indices(zone, width):
        if fine_mask[index]:
            continue
        excess = round(sum(plane[index] for plane in limited) - cap_bytes)
        if excess <= 0:
            continue
        order = sorted(CHROMATIC,
                       key=lambda plate: limited[plate][index], reverse=True)
        for plate in order:
            cut = min(excess, limited[plate][index])
            limited[plate][index] -= cut
            excess -= cut
            if excess == 0:
                break
        if excess > 0:
            raise ValueError(_violation_message(
                index, width, sum(plane[index] for plane in limited),
                zone.cap, False))
    return limited, zone_mask, fine_mask


def _plate_sums(planes, indices):
    return [sum(planes[plate][index] for index in indices) for plate in range(PLATE_COUNT)]


def zone_report(indices, targets, final, zone):
    area = zone.rect.area
    means = [100 * sum(final[plate][index] for index in indices) / (FULL_INK * area)
             for plate in range(PLATE_COUNT)]
    target_means = [100 * target / (FULL_INK * area) for target in targets]
    return {'rect': [zone.rect.x, zone.rect.y, zone.rect.width, zone.rect.height],
            'cap': round(zone.cap * 100),
            'targetMeans': [round(value, 3) for value in target_means],
            'means': [round(value, 3) for value in means],
            'pixels': area}


def _ceil_div(numerator, denominator):
    return -((-numerator) // denominator)


def apply_screen_zone(reference, continuous_limited, zone, width, height):
    """Build binary zone plates matching the continuous targets.

    Reference is the unlimited (globally limited) halftone proof using the same
    screen and registration. Fine-type dots and every K dot stay identical to
    that proof. At other points the chromatic plates are binary decision
    variables: existing reference dots may be removed and missing dots may be
    added, so the continuous coverage target is reached instead of dodging the
    cap by simply dropping ink. Every decision is bounded by the per-point cap.
    """
    zone_mask, fine_mask = build_masks(zone, width, height)
    indices = list(zone_indices(zone, width))
    point_cap = int(zone.cap_bytes // FULL_INK)

    # Every non-fine point is a chromatic decision point; fine points and the K
    # plate everywhere are frozen to the unlimited proof.
    variable = []
    for index in indices:
        bits = [reference[plate][index] // FULL_INK for plate in range(PLATE_COUNT)]
        if fine_mask[index]:
            if sum(bits) > point_cap:
                raise ValueError(_violation_message(
                    index, width, sum(bits) * FULL_INK, zone.cap, True))
        else:
            if bits[3] > point_cap:
                raise ValueError(_violation_message(
                    index, width, FULL_INK, zone.cap, False))
            variable.append(index)

    targets = _plate_sums(continuous_limited, indices)
    final = [bytearray(plane) for plane in reference]
    frozen_sums = [0] * PLATE_COUNT

    # Freeze fine-type points (all plates) and the K plate everywhere in zone.
    for index in indices:
        bits = [reference[plate][index] // FULL_INK for plate in range(PLATE_COUNT)]
        if fine_mask[index]:
            for plate in range(PLATE_COUNT):
                final[plate][index] = bits[plate] * FULL_INK
                frozen_sums[plate] += bits[plate]
        else:
            final[3][index] = bits[3] * FULL_INK
            frozen_sums[3] += bits[3]
            for plate in CHROMATIC:
                final[plate][index] = 0

    # Chromatic room over all decision points: any of C/M/Y may be placed where
    # the per-point cap (after frozen K) allows it.
    chromatic_room = sum(point_cap - reference[3][index] // FULL_INK
                         for index in variable)
    needs = []
    for plate in CHROMATIC:
        target = targets[plate]
        # Dot counts d satisfying |FULL_INK * d - target| <= FULL_INK.
        min_dots = _ceil_div(target - FULL_INK, FULL_INK)
        max_dots = (target + FULL_INK) // FULL_INK
        lower = max(0, min_dots - frozen_sums[plate])
        upper = max(0, max_dots - frozen_sums[plate])
        needs.append([plate, lower, upper, 0])
    if sum(need[1] for need in needs) > chromatic_room:
        names = ', '.join('CMY'[plate] for plate, need in enumerate(needs))
        raise ValueError(
            f'Ink zone target cannot be reached for plate(s) {names}: the '
            f'per-point cap of {round(zone.cap * 100)}% leaves {chromatic_room} '
            f'chromatic dots of room but the targets require '
            f'{sum(need[1] for need in needs)} within the one-pixel tolerance.')

    assignment, plate_flows = _assign(variable, reference, needs, point_cap)
    failing = ['CMY'[slot] for slot, need in enumerate(needs)
               if plate_flows[slot] < need[1]]
    if failing:
        names = ', '.join(failing)
        raise ValueError(
            f'Ink zone target cannot be reached for plate(s) {names}: the '
            f'per-point cap of {round(zone.cap * 100)}% leaves no binary dot '
            'assignment within one full-ink pixel of the continuous target.')
    for index, chosen in assignment.items():
        for plate in CHROMATIC:
            final[plate][index] = FULL_INK if plate in chosen else 0

    _verify(final, reference, indices, fine_mask, targets, point_cap, zone, width)
    return final, zone_report(indices, targets, final, zone)


def _assign(variable, reference, needs, point_cap):
    """Bounded flow: source -> paper point -> plate -> sink.

    Each plate must receive between its lower and upper bounds, so this is a
    lower-bound feasibility problem solved with a super source/sink, followed
    by a maximizing pass over the residual network.
    """
    source, sink = 0, 1
    point_base = 2
    plate_base = point_base + len(variable)
    super_source = plate_base + len(needs)
    super_sink = super_source + 1
    dinic = Dinic(super_sink + 1)
    point_edges = []
    demand = [0] * (super_sink + 1)

    for position, index in enumerate(variable):
        point_node = point_base + position
        black_bit = reference[3][index] // FULL_INK
        capacity = point_cap - black_bit
        if capacity <= 0:
            continue
        dinic.add_edge(source, point_node, capacity)
        # Any chromatic plate may print a dot here, whether or not the
        # unlimited proof had one: dots can be removed or added outside the
        # frozen fine-type points and K plate.
        for slot in range(len(needs)):
            edge = dinic.add_edge(point_node, plate_base + slot, 1)
            point_edges.append((edge, position, slot))

    for slot, (_, lower, upper, _) in enumerate(needs):
        dinic.add_edge(plate_base + slot, sink, upper - lower)
        # Lower-bound flow p->sink forces L out of p and L into sink.
        demand[plate_base + slot] -= lower
        demand[sink] += lower

    dinic.add_edge(sink, source, 10 ** 12)
    required = 0
    for node, value in enumerate(demand):
        if value > 0:
            dinic.add_edge(super_source, node, value)
            required += value
        elif value < 0:
            dinic.add_edge(node, super_sink, -value)
    if dinic.max_flow(super_source, super_sink) < required:
        return None, [0] * len(needs)

    # A feasible circulation exists; push as much residual flow as possible.
    dinic.max_flow(source, sink)
    chosen = {index: set() for index in variable}
    plate_flows = [0] * len(needs)
    for edge, position, slot in point_edges:
        if edge.cap == 0:
            chosen[variable[position]].add(needs[slot][0])
            plate_flows[slot] += 1
    return chosen, plate_flows


def _verify(final, reference, indices, fine_mask, targets, point_cap, zone, width):
    for index in indices:
        bits = [final[plate][index] // FULL_INK for plate in range(PLATE_COUNT)]
        if sum(bits) > point_cap:
            raise ValueError(_violation_message(
                index, width, sum(bits) * FULL_INK, zone.cap, bool(fine_mask[index])))
        if fine_mask[index]:
            for plate in range(PLATE_COUNT):
                if bits[plate] != reference[plate][index] // FULL_INK:
                    raise ValueError('Fine-type dots must match the unlimited proof.')
        else:
            if bits[3] != reference[3][index] // FULL_INK:
                raise ValueError('K plate inside the zone must match the unlimited proof.')
            # Chromatic plates are free binary decisions outside fine points.
    # The one-full-ink-pixel tolerance binds the chromatic targets; K is frozen.
    for plate in CHROMATIC:
        got = sum(final[plate][index] for index in indices)
        if abs(got - targets[plate]) > FULL_INK:
            name = 'CMY'[plate]
            raise ValueError(
                f'Ink zone target cannot be reached for the {name} plate: deviation '
                f'{(got - targets[plate]) / FULL_INK:+.2f} full-ink pixels exceeds one.')
