"""Continuous card-run simulation, planning and actual-run verification.

The paper guide roller keeps ink between sheets.  At every contact point the
roller gives the floor half of each ink to the card, keeps the rest, and picks
up the floor half of the card's own screened and registered ink to carry into
the next sheet.  Cleaning resets every contact to zero and is only possible in
the gaps the delivery order allows.  Transferred ink is a further ink layer
over the card's own ink; the composited RGB is rounded only once, at the end.
"""

from .composite import composite
from .density import INK_TABLE
from .orientation import LABELS, reading_point
from .package import package
from .paper import PAPERS
from .png import encode_png
from .separation import PLATES, separate
from .stage import finish_plates

INKS = 4
ZERO = (0, 0, 0, 0)
MAX_PLAN_NODES = 40000


def transfer(roller):
    """The floor half of each ink that the roller gives to the card."""
    return (roller[0] // 2, roller[1] // 2, roller[2] // 2, roller[3] // 2)


def plate_images(plates, width, height):
    """The four screened, registered plates as downloadable gray images."""
    return {name: encode_png(width, height, bytes(255 - value for value in plane),
                             color=False)
            for name, plane in zip(PLATES, plates)}


class Sample:
    """One roller contact, resolved onto the card in a given loading direction."""

    __slots__ = ('feed', 'x', 'y', 'index', 'own', 'base', 'clean', 'tolerance',
                 'regions', 'paper')

    def __init__(self, feed, x, y, index, own, paper, tolerance, regions, base):
        self.feed = feed
        self.x = x
        self.y = y
        self.index = index
        self.own = own
        self.base = base
        self.paper = paper
        self.clean = self.inks(own)
        self.tolerance = tolerance
        self.regions = regions

    def inks(self, layers):
        """Stack ink layers on the paper and round once, matching the composite."""
        value = []
        for channel, base in enumerate(self.paper):
            amount = base
            for plate in range(INKS):
                amount *= INK_TABLE[plate][channel][layers[plate]]
            value.append(round(amount))
        return tuple(value)

    def inks(self, layers):
        """Stack ink layers on the paper and round once, matching the composite."""
        value = []
        for channel, base in enumerate(self.paper):
            amount = base
            for plate in range(INKS):
                amount *= INK_TABLE[plate][channel][layers[plate]]
            value.append(round(amount))
        return tuple(value)

    def composited(self, transferred):
        """The card's own ink plus transferred ink, rounded once at the end."""
        value = []
        for channel, base in enumerate(self.paper):
            amount = base
            for plate in range(INKS):
                amount *= INK_TABLE[plate][channel][self.own[plate]]
            for plate in range(INKS):
                amount *= INK_TABLE[plate][channel][transferred[plate]]
            value.append(round(amount))
        return tuple(value)

    def differences(self, transferred):
        actual = self.composited(transferred)
        return [actual[channel] - self.clean[channel] for channel in range(3)]

    def passes(self, transferred):
        actual = self.composited(transferred)
        return all(abs(actual[channel] - self.clean[channel]) <= self.tolerance[channel]
                   for channel in range(3))


class PreparedCard:
    """A screened, registered card with the ink under every roller contact.

    Contact points live in feeder coordinates; each allowed loading direction
    resolves them to a different place on the card as the operator reads it.
    """

    def __init__(self, card, contacts):
        self.card = card
        self.width = card.width
        self.height = card.height
        self.paper = PAPERS[card.settings.paper]
        self.plates = finish_plates(
            separate(card.raster, card.settings.black, card.settings.ink),
            card.raster, card.settings)
        self.layouts = {}
        for orientation in card.orientations:
            samples = []
            for offset, feed in enumerate(contacts):
                x, y = reading_point(feed, self.width, self.height, orientation)
                index = y * self.width + x
                own = tuple(self.plates[plate][index] for plate in range(INKS))
                tolerance = card.requirement_at(x, y)
                regions = tuple(position for position, region
                                in enumerate(card.regions) if region.contains(x, y))
                samples.append(Sample(feed, x, y, index, own, self.paper, tolerance,
                                      regions, offset * INKS))
            self.layouts[orientation] = tuple(samples)

    def layout(self, orientation):
        return self.layouts[orientation]

    def moved(self, state, orientation):
        return tuple(transfer(state[sample.base:sample.base + INKS])
                     for sample in self.layout(orientation))

    def advance(self, state, orientation):
        """Feed the card; return (violations, next roller state)."""
        samples = self.layout(orientation)
        following = [0] * len(state)
        violations = []
        for sample in samples:
            base = sample.base
            moved = transfer(state[base:base + INKS])
            own = sample.own
            for plate in range(INKS):
                following[base + plate] = (state[base + plate] - moved[plate]
                                           + own[plate] // 2)
            if sample.tolerance is not None and not sample.passes(moved):
                violations.append({
                    'x': sample.x, 'y': sample.y,
                    'feed': {'x': sample.feed[0], 'y': sample.feed[1]},
                    'difference': sample.differences(moved),
                    'tolerance': list(sample.tolerance),
                    'regions': list(sample.regions),
                })
        return violations, tuple(following)


def prepare(delivery):
    return [PreparedCard(card, delivery.contacts) for card in delivery.cards]


def _unconstrained(delivery):
    """True when no protected region restricts transferred ink at all."""
    for card in delivery.cards:
        for region in card.regions:
            if any(level < 255 for level in region.effective(card.tolerance)):
                return False
    return True


def _prune_states(entries):
    """Pareto-minimal roller states; a state with less ink everywhere wins.

    ``entries`` maps a state to its back-reference.  Returns the same shape.
    Ink never removes a prior sheet's transferred ink, and each contact evolves
    independently, so a state that is no larger on any contact/channel can
    stand in for the larger one for every continuation.
    """
    unique = sorted(entries, key=sum)
    survivors = []
    kept = {}
    for state in unique:
        if any(_covers(other, state) for other in survivors):
            continue
        survivors.append(state)
        kept[state] = entries[state]
    return kept


def _covers(small, candidate):
    """True when ``small`` holds no more ink than ``candidate`` anywhere."""
    for left, right in zip(small, candidate):
        if left > right:
            return False
    return True


def _extend(prepared, delivery, start, zero):
    """Grow the longest feasible segment beginning at sheet ``start``.

    Returns ``(layers, end)`` where ``layers[k]`` maps roller states after
    feeding the first ``k`` sheets of the segment to ``(state_before, choice)``
    and ``end`` is the last sheet index that can be fed from a clean roller.
    """
    layers = [{zero: None}]
    end = start - 1
    while end + 1 < delivery.count:
        following = {}
        for state in layers[-1]:
            for orientation in delivery.cards[end + 1].orientations:
                violations, next_state = prepared[end + 1].advance(state, orientation)
                if violations:
                    continue
                following.setdefault(next_state, (state, orientation))
        if not following:
            break
        layers.append(_prune_states(following))
        end += 1
        if len(layers[-1]) > MAX_PLAN_NODES:
            raise ValueError('Delivery order is too large to plan exhaustively.')
    return layers, end


def _reconstruct(layers, start, end, orientations):
    if end < start:
        return
    state = min(layers[end - start + 1], key=sum)
    for offset in range(end, start - 1, -1):
        before, orientation = layers[offset - start + 1][state]
        orientations[offset] = orientation
        state = before


def _cleaning_free_walk(prepared, delivery):
    """Feed every card with no cleaning, choosing any direction that passes.

    Returns the orientations when a whole run passes without a cleaning, else
    ``None``.  Zero cleanings is unbeatable, so a hit is a complete answer.
    """
    state = (0,) * (len(delivery.contacts) * INKS)
    orientations = []
    for index, card in enumerate(delivery.cards):
        for orientation in card.orientations:
            violations, following = prepared[index].advance(state, orientation)
            if not violations:
                orientations.append(orientation)
                state = following
                break
        else:
            return None
    return orientations


def plan(delivery):
    """Fewest-cleaning feeding plan that keeps every protected region in tolerance.

    Cleaning resets the roller, so a run is a chain of independent segments,
    each fed from an empty roller.  Two facts make the greedy choice exact:

    * Ink is monotone: if one roller state is no larger than another on every
      contact and channel, it stays no larger after any sheet, and it passes a
      protected contact whenever the larger one does.  So a segment that can
      start at sheet ``s`` can also start at any later sheet ``s'`` (its
      roller is empty there, while the other segment still carries ink), with
      an end at least as far.
    * Therefore the furthest reachable end grows with the start, and any plan
      that cuts earlier can be shifted to the latest cleanable gap inside the
      reachable span without costing an extra cleaning.

    Taking the longest feasible segment and cutting at the latest cleanable gap
    inside it is thus optimal.
    """
    if _unconstrained(delivery):
        return _plan_result(delivery, [card.orientations[0] for card in delivery.cards],
                            [False] * delivery.count)
    prepared = prepare(delivery)
    walk = _cleaning_free_walk(prepared, delivery)
    if walk is not None:
        return _plan_result(delivery, walk, [False] * delivery.count)
    zero = (0,) * (len(delivery.contacts) * INKS)
    orientations = [None] * delivery.count
    cleaned_before = [False] * delivery.count
    start = 0
    while start < delivery.count:
        layers, end = _extend(prepared, delivery, start, zero)
        if end < start:
            return _infeasible(delivery, start)
        if end >= delivery.count - 1:
            _reconstruct(layers, start, end, orientations)
            break
        gaps = [gap for gap in range(start, end + 1) if delivery.cleanable(gap)]
        if not gaps:
            return _infeasible(delivery, end + 1)
        cut = max(gaps)
        _reconstruct(layers, start, cut, orientations)
        cleaned_before[cut + 1] = True
        start = cut + 1
    return _plan_result(delivery, orientations, cleaned_before)


def _infeasible(delivery, failed_at):
    return {
        'feasible': False,
        'cleanings': None,
        'cleaning_gaps': [],
        'cleanings_after': [],
        'orientations': [],
        'sheets': [{'number': index + 1,
                    'name': card.name,
                    'allowed_orientations': list(card.orientations),
                    'orientation': None,
                    'orientation_label': None,
                    'cleaned_before': False,
                    'regions': [region.as_dict(position) for position,
                                region in enumerate(card.regions)]}
                   for index, card in enumerate(delivery.cards)],
        'failed_sheet': failed_at + 1,
        'message': ('No feeding plan keeps every protected region within tolerance '
                    'using only the cleanable gaps on the delivery order; '
                    f'sheet {failed_at + 1} cannot be fed safely.'),
    }


def _plan_result(delivery, orientations, cleaned_before):
    gaps = [index for index in range(delivery.count - 1) if cleaned_before[index + 1]]
    cleanings = len(gaps)
    sheets = []
    for index, card in enumerate(delivery.cards):
        sheets.append({
            'number': index + 1,
            'name': card.name,
            'orientation': orientations[index],
            'orientation_label': LABELS[orientations[index]],
            'allowed_orientations': list(card.orientations),
            'cleaned_before': cleaned_before[index],
            'regions': [region.as_dict(position)
                        for position, region in enumerate(card.regions)],
        })
    return {
        'feasible': True,
        'cleanings': cleanings,
        'cleaning_gaps': gaps,
        'cleanings_after': [{'gap': gap, 'after_sheet': gap + 1,
                             'before_sheet': gap + 2} for gap in gaps],
        'orientations': orientations,
        'sheets': sheets,
        'message': f'Cleanings needed: {cleanings}.' if cleanings
                   else 'No cleaning is needed.',
    }


def _composites(prepared, moved, orientation):
    """Clean and smeared reading-direction composites for one card."""
    width, height = prepared.width, prepared.height
    clean = composite(prepared.plates, prepared.paper)
    pixels = bytearray(clean)
    for sample, transferred in zip(prepared.layout(orientation), moved):
        if any(transferred):
            value = sample.composited(transferred)
            start = sample.index * 3
            pixels[start:start + 3] = bytes(value)
    return {'composite': bytes(pixels), 'clean': clean}


def views(prepared, orientation, moved):
    """All downloadable reading-direction images for a fed card."""
    composites = _composites(prepared, moved, orientation)
    images = {name: encode_png(prepared.width, prepared.height, value)
              for name, value in composites.items()}
    images.update(plate_images(prepared.plates, prepared.width, prepared.height))
    return images


def preview(delivery):
    """Clean reading-direction views of every card, before any planning."""
    prepared = prepare(delivery)
    sheets = []
    for index, card in enumerate(delivery.cards):
        orientation = card.orientations[0]
        still = tuple(ZERO for _ in prepared[index].layout(orientation))
        images = views(prepared[index], orientation, still)
        sheets.append({'number': index + 1,
                       'name': card.name,
                       'width': card.width,
                       'height': card.height,
                       'orientation': orientation,
                       'orientation_label': LABELS[orientation],
                       'allowed_orientations': list(card.orientations),
                       'regions': [region.as_dict(position) for position,
                                   region in enumerate(card.regions)],
                       'tolerance': list(card.tolerance),
                       'images': images})
    return {'sheets': sheets,
            'contacts': [{'x': x, 'y': y} for x, y in delivery.contacts],
            'cleanable_gaps': [index for index, allowed in enumerate(delivery.gaps)
                               if allowed]}


def replay(delivery, orientations, cleaning_gaps):
    """Replay a recorded run, rendering every card in its reading direction."""
    prepared = prepare(delivery)
    state = (0,) * (len(delivery.contacts) * INKS)
    sheets = []
    total = 0
    for index, card in enumerate(delivery.cards):
        cleaned = index - 1 in cleaning_gaps
        if cleaned:
            state = (0,) * (len(delivery.contacts) * INKS)
        orientation = orientations[index]
        moved = prepared[index].moved(state, orientation)
        violations, state = prepared[index].advance(state, orientation)
        for violation in violations:
            violation['sheet'] = index + 1
            violation['sheet_name'] = card.name
        total += len(violations)
        sheets.append({
            'number': index + 1,
            'name': card.name,
            'orientation': orientation,
            'orientation_label': LABELS[orientation],
            'cleaned_before': cleaned,
            'width': card.width,
            'height': card.height,
            'passed': not violations,
            'violations': violations,
            'images': views(prepared[index], orientation, moved),
        })
    archive = {}
    for sheet in sheets:
        prefix = f'sheet-{sheet["number"]:02d}'
        for kind, image in sheet['images'].items():
            archive[f'{prefix}-{kind}'] = image
    return {
        'passed': total == 0,
        'violations': total,
        'cleanings': len(cleaning_gaps),
        'cleaning_gaps': list(cleaning_gaps),
        'sheets': sheets,
        'zip': package(archive),
        'zip_name': 'actual-run.zip',
    }


def plate_archive(delivery):
    """The four screened, registered plates of each card, in reading direction."""
    prepared = prepare(delivery)
    return [plate_images(prepared[index].plates, card.width, card.height)
            for index, card in enumerate(delivery.cards)]
