"""Printable registration targets stamped on every ink plate.

Four targets sit at explicit paper positions, one near each corner.  Each
target is a solid dot inside a single ring plus a coded set of diagonal
ticks (orientation tick, two id bits, one parity bit), surrounded by a
quiet ring and a knocked-out buffer disc, so chart patches or artwork
near the paper edge can never be mistaken for a target.  Marks are solid
ink, survive the halftone screen, and travel with the plate's actual
placement.  Features are kept wide and widely spaced so interpolation
during slight rotation cannot merge them beyond recognition.
"""
from math import atan2, degrees, hypot

INSET = 60          # target centre distance from each paper edge, px
RADIUS = 15         # detected quiet disc radius, px
KNOCKOUT = 19       # erased disc radius, px; the ring beyond RADIUS absorbs
                    # interpolation bleed from the surrounding artwork
MIN_SIZE = 168      # smallest paper side that carries targets
_TICK_ANGLES = (45.0, 315.0, 225.0, 135.0)   # NE, SE, SW, NW (math sense)
_TICK_HALF_WIDTH = 11.0                      # angular half width, degrees


def nominal_centers(width, height):
    """Explicit paper positions of the four targets, clockwise from top-left."""
    return [(INSET, INSET), (width - 1 - INSET, INSET),
            (INSET, height - 1 - INSET), (width - 1 - INSET, height - 1 - INSET)]


def _tick_at(dx, dy, r):
    if not 11.0 <= r <= 13.5:
        return None
    angle = degrees(atan2(-dy, dx)) % 360.0
    for index, centre in enumerate(_TICK_ANGLES):
        if abs((angle - centre + 180.0) % 360.0 - 180.0) <= _TICK_HALF_WIDTH:
            return index
    return None


class _Template:
    """Ink pixels, quiet-ring guard pixels and tick code of one target."""

    __slots__ = ('ink', 'guard', 'ticks', 'pattern', 'centroid')

    def __init__(self, index):
        bit0, bit1 = index & 1, index >> 1
        self.pattern = (True, bool(bit0), bool(bit1), bool(bit0 ^ bit1))
        self.ink, self.guard = [], []
        self.ticks = ([], [], [], [])
        for dy in range(-RADIUS, RADIUS + 1):
            for dx in range(-RADIUS, RADIUS + 1):
                if dx * dx + dy * dy > RADIUS * RADIUS:
                    continue
                r = hypot(dx, dy)
                tick = _tick_at(dx, dy, r)
                if tick is not None:
                    self.ticks[tick].append((dx, dy))
                    if self.pattern[tick]:
                        self.ink.append((dx, dy))
                elif r <= 3.0 or 6.5 <= r <= 8.5:
                    self.ink.append((dx, dy))
                elif r > 13.5:
                    self.guard.append((dx, dy))
                # Gaps between features stay unchecked: interpolation may
                # legitimately darken them when the sheet is rotated.
        self.centroid = (sum(dx for dx, _ in self.ink) / len(self.ink),
                         sum(dy for _, dy in self.ink) / len(self.ink))


_TEMPLATES = tuple(_Template(index) for index in range(4))


def template(index):
    return _TEMPLATES[index]


def draw_targets(plate, width, height):
    """Stamp the four targets on a plate, knocking out artwork underneath."""
    if width < MIN_SIZE or height < MIN_SIZE:
        return plate
    out = bytearray(plate)
    for index, (cx, cy) in enumerate(nominal_centers(width, height)):
        mark = template(index)
        for dy in range(-KNOCKOUT, KNOCKOUT + 1):
            for dx in range(-KNOCKOUT, KNOCKOUT + 1):
                if dx * dx + dy * dy <= KNOCKOUT * KNOCKOUT:
                    out[(cy + dy) * width + cx + dx] = 0
        for dx, dy in mark.ink:
            out[(cy + dy) * width + cx + dx] = 255
    return out
