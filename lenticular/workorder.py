"""Work order parsing and validation.

A work order is a plain JSON document:

{
  "width", "height"     paper grid in cells
  "paper"               exposed-paper RGB, e.g. [250, 249, 244]
  "ink"                 full-black-ink RGB, e.g. [29, 34, 40]
  "offset": [dx, dy]    whole-cell registration shift of the black plate
  "angles": [
    {"target": [...],   flattened RGB, width*height*3 integers
     "tolerance": ...,  one integer or [tR,tG,tB] or a flattened per-cell list
     "samples": [       one entry per target cell, row-major
       [{"x", "y", "w"}, ... up to five samples, weights 1..16
     ]},
    ... exactly two angles
  ]
}
"""
from dataclasses import dataclass

MAX_SIDE = 512
MAX_CELLS = 60_000
MAX_SAMPLES_PER_CELL = 5
MAX_WEIGHT = 16
MAX_OFFSET = 512


def _channel(value, label):
    if type(value) is not int or not 0 <= value <= 255:
        raise ValueError(f'{label} must be an integer from 0 to 255.')
    return value


def _color(value, label):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f'{label} must be an RGB triplet.')
    return tuple(_channel(part, f'{label} channel {index}') for index, part in enumerate(value))


@dataclass(frozen=True)
class Sample:
    x: int
    y: int
    w: int


@dataclass(frozen=True)
class Angle:
    target: tuple          # flattened RGB triplets, one per cell
    tolerance: tuple       # one (tR, tG, tB) triplet per cell
    samples: tuple         # tuple of tuples of Sample, one entry per cell


@dataclass(frozen=True)
class WorkOrder:
    width: int
    height: int
    paper: tuple
    ink: tuple
    dx: int
    dy: int
    angles: tuple

    @property
    def cells(self):
        return self.width * self.height


def _grid(value):
    if type(value) is not int or not 1 <= value <= MAX_SIDE:
        raise ValueError(f'Grid dimensions must be integers from 1 to {MAX_SIDE}.')
    return value


def _offset(value):
    if type(value) is not int or abs(value) > MAX_OFFSET:
        raise ValueError(f'Plate offsets must be integers from -{MAX_OFFSET} to +{MAX_OFFSET}.')
    return value


def _tolerance(raw, cells, label):
    """Accept a scalar, an RGB triplet or a flattened per-cell triplet list."""
    if type(raw) is int and 0 <= raw <= 255:
        return tuple((raw, raw, raw) for _ in range(cells))
    if isinstance(raw, list) and len(raw) == 3 and all(type(v) is int for v in raw):
        triplet = tuple(_channel(v, f'{label} channel') for v in raw)
        return tuple(triplet for _ in range(cells))
    if isinstance(raw, list) and len(raw) == cells * 3:
        result = []
        for index in range(cells):
            result.append(tuple(_channel(raw[index * 3 + c], f'{label} cell {index}')
                                for c in range(3)))
        return tuple(result)
    raise ValueError(f'{label} must be a scalar, an RGB triplet, or {cells * 3} channel values.')


def _target(raw, cells, label):
    if not isinstance(raw, list) or len(raw) != cells * 3:
        raise ValueError(f'{label} must contain {cells * 3} channel values.')
    return tuple(_channel(value, f'{label} channel') for value in raw)


def _samples(raw, width, height, label):
    if not isinstance(raw, list) or len(raw) != width * height:
        raise ValueError(f'{label} samples must contain one entry per target cell.')
    result = []
    for cell, entry in enumerate(raw):
        if not isinstance(entry, list) or not 1 <= len(entry) <= MAX_SAMPLES_PER_CELL:
            raise ValueError(f'{label} cell {cell} needs 1..{MAX_SAMPLES_PER_CELL} samples.')
        points = []
        seen = set()
        for item in entry:
            if not isinstance(item, dict):
                raise ValueError(f'{label} cell {cell} samples must be objects.')
            x, y, w = item.get('x'), item.get('y'), item.get('w')
            if type(x) is not int or type(y) is not int:
                raise ValueError(f'{label} cell {cell} sample coordinates must be integers.')
            if not (0 <= x < width and 0 <= y < height):
                raise ValueError(f'{label} cell {cell} sample is outside the paper grid.')
            target_x, target_y = cell % width, cell // width
            if abs(x - target_x) > 1 or abs(y - target_y) > 1:
                raise ValueError(f'{label} cell {cell} sample must stay inside its 3×3 neighborhood.')
            if type(w) is not int or not 1 <= w <= MAX_WEIGHT:
                raise ValueError(f'{label} cell {cell} weight must be 1..{MAX_WEIGHT}.')
            if (x, y) in seen:
                raise ValueError(f'{label} cell {cell} lists the same paper cell twice.')
            seen.add((x, y))
            points.append(Sample(x, y, w))
        result.append(tuple(points))
    return tuple(result)


def parse_order(document):
    if not isinstance(document, dict):
        raise ValueError('Work order must be an object.')
    width = _grid(document.get('width'))
    height = _grid(document.get('height'))
    cells = width * height
    if cells > MAX_CELLS:
        raise ValueError(f'Work order exceeds {MAX_CELLS} paper cells.')
    paper = _color(document.get('paper'), 'Paper color')
    ink = _color(document.get('ink'), 'Ink color')
    offset = document.get('offset', [0, 0])
    if not isinstance(offset, list) or len(offset) != 2:
        raise ValueError('Plate offset must be [dx, dy].')
    dx, dy = _offset(offset[0]), _offset(offset[1])
    raw_angles = document.get('angles')
    if not isinstance(raw_angles, list) or len(raw_angles) != 2:
        raise ValueError('Provide sampling tables and targets for exactly two angles.')
    angles = []
    for index, raw in enumerate(raw_angles):
        if not isinstance(raw, dict):
            raise ValueError(f'Angle {index} must be an object.')
        label = f'Angle {index}'
        angles.append(Angle(
            _target(raw.get('target'), cells, label + ' target'),
            _tolerance(raw.get('tolerance', 0), cells, label + ' tolerance'),
            _samples(raw.get('samples'), width, height, label)))
    return WorkOrder(width, height, paper, ink, dx, dy, tuple(angles))
