"""Per-paper calibration records built from printed step measurements.

A record captures the behavior of one device state on one paper stock:
the blank paper RGB and, for every ink plate, two to eight measured ink
amounts together with the RGB read from the printed patch.

Each ink's per-channel transmittance factor is the measured reading
divided by the blank-paper reading.  Overlapping inks act together by
multiplying their factors on every channel, matching the continuous-tone
proof model used elsewhere in the press.
"""
from dataclasses import dataclass

PLATES = ('C', 'M', 'Y', 'K')
MIN_STEPS, MAX_STEPS = 2, 8


def _int(value, name, lower, upper):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(f'{name} must be an integer from {lower} to {upper}.')
    return value


def _str(value, name, limit):
    if not isinstance(value, str) or not value or len(value) > limit:
        raise ValueError(f'{name} must be text of at most {limit} characters.')
    return value


def _rgb(value, name):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f'{name} must hold three channel readings.')
    return tuple(_int(channel, f'{name} channel', 0, 255) for channel in value)


@dataclass(frozen=True)
class Step:
    amount: int
    reading: tuple


@dataclass(frozen=True)
class Calibration:
    record_id: str
    paper: str
    blank: tuple
    plates: tuple

    @classmethod
    def parse(cls, document, record_id=''):
        if not isinstance(document, dict):
            raise ValueError('Calibration must be an object.')
        paper = _str(document.get('paper', 'Calibrated paper'), 'Paper name', 64)
        blank = _rgb(document.get('blank'), 'Blank paper')
        if any(channel <= 0 for channel in blank):
            raise ValueError('Blank paper readings must be positive on every channel.')
        steps_doc = document.get('plates')
        if not isinstance(steps_doc, dict):
            raise ValueError('Calibration needs measured plates.')
        plates = []
        for name in PLATES:
            rows = steps_doc.get(name)
            if not isinstance(rows, list) or not MIN_STEPS <= len(rows) <= MAX_STEPS:
                raise ValueError(
                    f'{name} needs {MIN_STEPS} to {MAX_STEPS} measured ink amounts.')
            steps = []
            previous_amount = 0
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError('Each measured step must be an object.')
                amount = _int(row.get('amount'), f'{name} ink amount', 1, 255)
                if amount <= previous_amount:
                    raise ValueError(f'{name} ink amounts must be strictly increasing.')
                reading = _rgb(row.get('reading'), f'{name} reading')
                if any(measured > base for measured, base in zip(reading, blank)):
                    raise ValueError('Readings cannot exceed the blank paper value.')
                if steps and any(latest > earlier
                                 for latest, earlier in zip(reading, steps[-1].reading)):
                    raise ValueError(
                        f'{name} channel readings must stay flat or fall as ink rises.')
                steps.append(Step(amount, reading))
                previous_amount = amount
            plates.append(tuple(steps))
        return cls(record_id, paper, tuple(blank), tuple(plates))

    def amounts(self, plate):
        return (0,) + tuple(step.amount for step in self.plates[plate])

    def factor(self, plate, amount):
        """Per-channel transmittance factor of one ink at one amount."""
        if amount == 0:
            return (1.0, 1.0, 1.0)
        for step in self.plates[plate]:
            if step.amount == amount:
                return tuple(reading / base
                             for reading, base in zip(step.reading, self.blank))
        raise ValueError('Plates may only use measured amounts or zero.')

    def as_document(self):
        return {
            'id': self.record_id,
            'paper': self.paper,
            'blank': list(self.blank),
            'plates': {name: [{'amount': step.amount, 'reading': list(step.reading)}
                              for step in self.plates[index]]
                       for index, name in enumerate(PLATES)},
        }


class Solver:
    """Enumerates measurable ink combinations and matches target colors.

    Every entry is an ink-amount tuple drawn only from zero and the measured
    amounts; entries whose total exceeds the ink limit are discarded.  A
    four-gray-level Chebyshev (26-neighbor king move) distance-transform grid
    makes the fallback (smallest worst-channel difference) a near-constant
    lookup while keeping the exact optimum, and a hash index resolves the ±2
    reachability rule.
    """

    CELL = 4
    SIDE = 64
    PLANE = SIDE * SIDE
    VOLUME = SIDE ** 3

    def __init__(self, calibration, maximum):
        from array import array
        self.calibration = calibration
        self.limit = int(maximum * 255)
        choices = [calibration.amounts(plate) for plate in range(len(PLATES))]
        factors = [[calibration.factor(plate, amount) for amount in choices[plate]]
                   for plate in range(len(PLATES))]
        self.entries = []
        self._build(choices, factors, [], [], 0)
        self.entries.sort(key=lambda entry: entry[0])
        self.amounts = [entry[0] for entry in self.entries]
        self.predicted = [entry[1] for entry in self.entries]
        self.ink_total = [sum(entry[0]) for entry in self.entries]
        self.index = {}
        for position, color in enumerate(self.predicted):
            self.index.setdefault(color, position)

        self.source_cells = {}
        for position, color in enumerate(self.predicted):
            cell = self._cell_index(color)
            self.source_cells.setdefault(cell, []).append(position)
        empty = self.SIDE * 2
        dist = array('h', [empty]) * self.VOLUME
        label = array('I', [0]) * self.VOLUME
        for cell, positions in self.source_cells.items():
            dist[cell] = 0
            label[cell] = positions[0]
        self._distance_transform(dist, label)
        self.dist = dist
        self.label = label
        self._precompute_fallback()

    def _precompute_fallback(self):
        """Gather, per cell, source positions within grid distance D or D+1.

        D is the nearest-source distance.  The exact minimax source for any RGB
        target mapped to a cell always sits among these candidates, so farther
        sources are discarded.  Each source runs a bounded breadth-first search
        and is retained only up to depth D+1 of each reached cell; the per-source
        visited set records every (cell, source) pair once.
        """
        from collections import deque
        side, plane = self.SIDE, self.PLANE
        candidates = [[] for _ in range(self.VOLUME)]
        neighbors = tuple((dr, dg, db)
                          for dr in (-1, 0, 1) for dg in (-1, 0, 1)
                          for db in (-1, 0, 1)
                          if not (dr == 0 and dg == 0 and db == 0))
        for source_cell, positions in self.source_cells.items():
            candidates[source_cell].extend(positions)
            seen = {source_cell}
            queue = deque([(source_cell, 0)])
            while queue:
                cell, depth = queue.popleft()
                red, green, blue = self._cell_coords(cell)
                for dr, dg, db in neighbors:
                    nr, ng, nb = red + dr, green + dg, blue + db
                    if not (0 <= nr < side and 0 <= ng < side
                            and 0 <= nb < side):
                        continue
                    nxt = nr * plane + ng * side + nb
                    next_depth = depth + 1
                    if next_depth > self.dist[nxt] + 1 or nxt in seen:
                        continue
                    seen.add(nxt)
                    candidates[nxt].extend(positions)
                    queue.append((nxt, next_depth))
        self.candidates = [tuple(bag) for bag in candidates]

    def _build(self, choices, factors, chosen, picked, total):
        plate = len(chosen)
        if plate == len(PLATES):
            amounts = tuple(chosen)
            channel_factors = [factors[plane][picked[plane]]
                               for plane in range(len(PLATES))]
            predicted = tuple(round(
                self.calibration.blank[channel]
                * product(item[channel] for item in channel_factors))
                for channel in range(3))
            self.entries.append((amounts, predicted, channel_factors))
            return
        for option_index, option in enumerate(choices[plate]):
            if total + option <= self.limit:
                self._build(choices, factors, chosen + [option],
                            picked + [option_index], total + option)

    def _cell_index(self, color):
        r, g, b = (channel // self.CELL for channel in color)
        return r * self.PLANE + g * self.SIDE + b

    def _cell_coords(self, cell):
        return cell // self.PLANE, (cell // self.SIDE) % self.SIDE, cell % self.SIDE

    def _distance_transform(self, dist, label):
        """Exact L∞ distance to nearest source.

        L∞ on a grid equals the shortest 26-neighbor (king move) path, so two
        raster scans with complete forward/backward masks reproduce it exactly;
        every edge has unit weight.
        """
        side, plane = self.SIDE, self.PLANE
        forward = (
            [(-1, dg, db) for dg in (-1, 0, 1) for db in (-1, 0, 1)]
            + [(0, -1, db) for db in (-1, 0, 1)]
            + [(0, 0, -1)])
        backward = [(-dr, -dg, -db) for dr, dg, db in forward]
        self._scan(dist, label, forward, range(side), range(side), range(side))
        self._scan(dist, label, backward,
                   range(side - 1, -1, -1),
                   range(side - 1, -1, -1),
                   range(side - 1, -1, -1))

    def _scan(self, dist, label, offsets, reds, greens, blues):
        side, plane = self.SIDE, self.PLANE
        for red in reds:
            r_base = red * plane
            for green in greens:
                base = r_base + green * side
                for blue in blues:
                    current = base + blue
                    best_distance, best_label = dist[current], label[current]
                    for dr, dg, db in offsets:
                        nr, ng, nb = red + dr, green + dg, blue + db
                        if not (0 <= nr < side and 0 <= ng < side
                                and 0 <= nb < side):
                            continue
                        neighbor = current + dr * plane + dg * side + db
                        candidate_distance = dist[neighbor] + 1
                        if candidate_distance < best_distance or (
                                candidate_distance == best_distance
                                and label[neighbor] < best_label):
                            best_distance = candidate_distance
                            best_label = label[neighbor]
                    dist[current], label[current] = best_distance, best_label

    def search(self, target):
        """Return (amounts, predicted, reachable, residual) for one RGB target.

        Reachable means a measured combination predicts within two gray levels
        on every channel.  Otherwise the over-limit-free combination with the
        smallest worst-channel difference is returned and the gap is reported.
        """
        exact = self.index.get(target)
        if exact is not None:
            return self._result(exact, True, 0)
        for radius in (1, 2):
            candidate = self._ring(target, radius)
            if candidate is not None:
                return self._result(candidate, True, radius)
        return self._nearest(target)

    def _ring(self, target, radius):
        best = None
        for red in range(target[0] - radius, target[0] + radius + 1):
            if not 0 <= red <= 255:
                continue
            for green in range(target[1] - radius, target[1] + radius + 1):
                if not 0 <= green <= 255:
                    continue
                for blue in range(target[2] - radius, target[2] + radius + 1):
                    position = self.index.get((red, green, blue))
                    if position is not None and (best is None or position < best):
                        best = position
        return best

    def _result(self, position, reachable, residual):
        return self.amounts[position], self.predicted[position], reachable, residual

    def _nearest(self, target):
        best_position, best_key = None, None
        for position in self.candidates[self._cell_index(target)]:
            color = self.predicted[position]
            difference = (abs(color[0] - target[0]),
                          abs(color[1] - target[1]),
                          abs(color[2] - target[2]))
            key = (max(difference), sum(difference), self.ink_total[position])
            if best_key is None or key < best_key:
                best_key, best_position = key, position
        return self._result(best_position, False, best_key[0])


def product(values):
    result = 1.0
    for value in values:
        result *= value
    return result


def composite_calibrated(plates, calibration):
    """Recompute the delivered color from the calibrated ink plates."""
    output = bytearray(len(plates[0]) * 3)
    tables = [{amount: calibration.factor(plate, amount)
               for amount in calibration.amounts(plate)}
              for plate in range(len(PLATES))]
    for index, amounts in enumerate(zip(*plates)):
        for channel, base in enumerate(calibration.blank):
            value = base
            for plate, amount in enumerate(amounts):
                value *= tables[plate][amount][channel]
            output[index * 3 + channel] = round(value)
    return output
