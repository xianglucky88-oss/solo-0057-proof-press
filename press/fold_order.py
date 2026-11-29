"""Parsing and validation of a fold-over window work order.

A work order drives one flat sheet printed on both sides, die-cut with a
rectangular window on the fixed left-hand panel, creased on a vertical sheet
cell edge, and folded so the right-hand panel goes *under* the left panel.

Everything is expressed in the flat sheet's printed-side-up pixel coordinates,
so a physical spot keeps one coordinate on both sides.

The order carries

* the nominal crease (a sheet cell edge) and the nominal window on the left
  panel,
* one or more glue rectangles on the left panel,
* an RGB sign-off sample the same size as the window, with a per-channel
  tolerance (one triple or one triple per window pixel),
* the back-side retouch region(s) in sheet coordinates,
* the die-cut / crease combinations to prove; the nominal combination is
  always included.

The die-cut offset moves the window, its sign-off sample and the glue
rectangles by whole pixels.  The crease only moves along cell edges.
"""

from dataclasses import dataclass

from .geometry import Rect
from .raster import LIMIT

MAX_CONDITIONS = 4096
MAX_OFFSET = 512

RECT_KEYS = ('x', 'y', 'width', 'height')


@dataclass(frozen=True)
class Condition:
    index: int
    die: tuple             # (dx, dy) whole-pixel die-cut shift
    crease: int            # sheet cell edge
    window: Rect           # die-shifted window (left-panel coordinates)
    glues: tuple           # die-shifted glue rectangles (left panel)

    def as_dict(self):
        return {'index': self.index, 'die': list(self.die),
                'crease': self.crease, 'window': self.window.as_dict(),
                'glue': [rect.as_dict() for rect in self.glues]}


@dataclass(frozen=True)
class WorkOrder:
    crease: int
    window: Rect
    glues: tuple
    signature: tuple       # (window.width * window.height) of (r, g, b)
    tolerance: tuple       # same length, of (tr, tg, tb)
    patch: tuple           # tuple of Rect in sheet coordinates
    conditions: tuple      # tuple of Condition

    @property
    def window_size(self):
        return self.window.width, self.window.height


def _integer(value, name):
    if type(value) is not int:
        raise ValueError(f'{name} must be an integer.')
    return value


def _rect(document, name):
    if not isinstance(document, dict):
        raise ValueError(f'{name} must be an object.')
    if not all(key in document for key in RECT_KEYS):
        raise ValueError(f'{name} needs x, y, width and height.')
    x = _integer(document['x'], f'{name}.x')
    y = _integer(document['y'], f'{name}.y')
    width = _integer(document['width'], f'{name}.width')
    height = _integer(document['height'], f'{name}.height')
    if width <= 0 or height <= 0:
        raise ValueError(f'{name} must have a positive size.')
    if width > LIMIT or height > LIMIT:
        raise ValueError(f'{name} is larger than the sheet limit.')
    return Rect(x, y, width, height)


def _rects(value, name, allow_empty=False):
    if isinstance(value, dict):
        values = [value]
    elif isinstance(value, list):
        if not value and allow_empty:
            return ()
        if not value:
            raise ValueError(f'{name} must be a rectangle or a non-empty list.')
        values = value
    else:
        raise ValueError(f'{name} must be a rectangle or a non-empty list.')
    return tuple(_rect(item, name) for item in values)


def _channel(value, name, upper):
    value = _integer(value, name)
    if not 0 <= value <= upper:
        raise ValueError(f'{name} must be an integer between 0 and {upper}.')
    return value


def _triple(value, name, upper):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f'{name} entries must be RGB triples.')
    return tuple(_channel(channel, name, upper) for channel in value)


def _is_triple(value):
    return (isinstance(value, list) and len(value) == 3
            and all(type(channel) is int for channel in value))


def _grid(value, width, height, name, upper):
    """Flatten a flat or 2-D grid of RGB triples to ``width * height`` triples."""
    if not isinstance(value, list) or not value:
        raise ValueError(f'{name} must be a list of RGB triples.')
    if _is_triple(value[0]):
        flat = value
    elif isinstance(value[0], list) and all(
            isinstance(row, list) and len(row) == width for row in value):
        if len(value) != height:
            raise ValueError(f'{name} must have one row per window row.')
        flat = [triple for row in value for triple in row]
    else:
        raise ValueError(f'{name} must be a flat or 2-D grid of RGB triples.')
    if len(flat) != width * height:
        raise ValueError(f'{name} must have one entry per window pixel.')
    return tuple(_triple(item, name, upper) for item in flat)


def _die(value):
    if isinstance(value, dict):
        value = [value.get('dx', value.get('x')),
                 value.get('dy', value.get('y'))]
    if (not isinstance(value, list) or len(value) != 2
            or any(type(component) is not int or abs(component) > MAX_OFFSET
                   for component in value)):
        raise ValueError('A die cut must be two integer pixel offsets.')
    return tuple(value)


def _first(document, names):
    for name in names:
        if name in document:
            return document[name]
    return None


def _condition_pairs(document, crease, dies, creases):
    if 'conditions' in document:
        raw = document['conditions']
        if not isinstance(raw, list) or not 0 < len(raw) <= MAX_CONDITIONS:
            raise ValueError('conditions must be a non-empty list.')
        pairs = []
        for entry in raw:
            if not isinstance(entry, dict):
                raise ValueError('Each condition must be an object.')
            edge = entry.get('crease', crease)
            pairs.append((_die(entry.get('die', [0, 0])),
                          _integer(edge, 'condition crease')))
        return pairs
    raw_dies = dies if dies is not None else [[0, 0]]
    raw_creases = creases if creases is not None else [crease]
    if not isinstance(raw_dies, list) or not raw_dies:
        raise ValueError('dies must be a non-empty list of offsets.')
    if not isinstance(raw_creases, list) or not raw_creases:
        raise ValueError('creases must be a non-empty list of cell edges.')
    die_list = [_die(die) for die in raw_dies]
    edge_list = [_integer(edge, 'crease') for edge in raw_creases]
    return [(die, edge) for die in die_list for edge in edge_list]


def parse(document, width, height):
    """Validate a work order for a ``width × height`` flat sheet."""
    if not isinstance(document, dict):
        raise ValueError('Work order must be an object.')
    crease = _integer(document.get('crease'), 'crease')
    if not 0 < crease < width:
        raise ValueError('The nominal crease must lie strictly inside the sheet.')
    window = _rect(document.get('window'), 'window')
    if window.width > width or window.height > height:
        raise ValueError('The window is larger than the sheet.')
    glue_raw = _first(document, ('glue', 'glues', 'adhesive', 'gluePositions'))
    if glue_raw is None:
        raise ValueError('The work order needs at least one glue position.')
    glues = _rects(glue_raw, 'glue')
    size = window.width * window.height
    if 'signature' not in document:
        raise ValueError('The work order needs an RGB sign-off sample.')
    signature_raw = document['signature']
    if _is_triple(signature_raw):
        triple = tuple(_channel(channel, 'signature', 255)
                       for channel in signature_raw)
        signature = (triple,) * size
    elif (size > 1 and isinstance(signature_raw, list) and len(signature_raw) == 1
          and _is_triple(signature_raw[0])):
        triple = tuple(_channel(channel, 'signature', 255)
                       for channel in signature_raw[0])
        signature = (triple,) * size
    else:
        signature = _grid(signature_raw, window.width, window.height,
                          'signature', 255)
    if 'tolerance' not in document:
        raise ValueError('The work order needs a channel tolerance.')
    tolerance_raw = document['tolerance']
    if (isinstance(tolerance_raw, list) and len(tolerance_raw) == 3
            and all(type(value) is int for value in tolerance_raw)):
        triple = tuple(_channel(value, 'tolerance', 255) for value in tolerance_raw)
        tolerance = (triple,) * size
    else:
        tolerance = _grid(tolerance_raw, window.width, window.height,
                          'tolerance', 255)
    patch_raw = _first(document, ('patch', 'patches', 'retouch'))
    patch = (_rects(patch_raw, 'patch', allow_empty=True)
             if patch_raw is not None else ())
    pairs = _condition_pairs(document, crease,
                             _first(document, ('dies', 'dieCuts')),
                             _first(document, ('creases',)))
    ordered, seen = [], set()
    for die, edge in pairs:
        key = (die, edge)
        if key in seen:
            continue
        seen.add(key)
        ordered.append(key)
    if ((0, 0), crease) not in seen:
        ordered.append(((0, 0), crease))
    if len(ordered) > MAX_CONDITIONS:
        raise ValueError('Too many die-cut / crease combinations.')
    conditions = []
    for index, (die, edge) in enumerate(ordered):
        if not 0 < edge < width:
            raise ValueError(f'Condition {index} has a crease outside the sheet.')
        conditions.append(Condition(index, die, edge, window.moved(*die),
                                    tuple(rect.moved(*die) for rect in glues)))
    return WorkOrder(crease, window, glues, signature, tolerance, patch,
                     tuple(conditions))
