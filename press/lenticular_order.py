"""Parsing and validation of a lenticular work order.

A work order describes one binary black plate covering a ``width × height``
sheet of cells. Two viewing angles each provide

* a target RGB grid matching the sheet dimensions,
* per-cell channel tolerances (one triple, or one triple per cell),
* a sampling table mapping every target cell to 1-5 paper positions, each
  carrying an integer weight from 1 to 16 and lying within a 3×3 cell window
  of its target cell.

The plate is shifted on press by a single whole-cell offset; ink moved beyond
the sheet edge does not print and positions left empty read as bare paper.
"""

from dataclasses import dataclass

from .paper import PAPERS
from .raster import LIMIT

MAX_SAMPLES = 5
MAX_WEIGHT = 16
MIN_WEIGHT = 1
ANGLE_COUNT = 2


@dataclass(frozen=True)
class Sample:
    x: int
    y: int
    weight: int


@dataclass(frozen=True)
class Angle:
    target: tuple          # (height * width * 3) flat RGB bytes
    tolerances: tuple      # (height * width * 3) flat non-negative ints
    samples: tuple         # per target cell: tuple of Sample


@dataclass(frozen=True)
class WorkOrder:
    width: int
    height: int
    paper: str
    offset: tuple          # (dx, dy) whole-cell plate shift on press
    angles: tuple          # two Angle objects

    @property
    def cells(self):
        return self.width * self.height


def _grid_dimensions(document):
    width, height = document.get('width'), document.get('height')
    if type(width) is not int or type(height) is not int:
        raise ValueError('Sheet width and height must be integers.')
    if not 1 <= width <= LIMIT or not 1 <= height <= LIMIT:
        raise ValueError(f'Sheet dimensions must be between 1 and {LIMIT} cells.')
    return width, height


def _as_int(value, message):
    if type(value) is not int:
        raise ValueError(message)
    return value


def _rgb_grid(document, key, width, height):
    values = document.get(key)
    if not isinstance(values, list) or len(values) != width * height:
        raise ValueError(f'{key} must list one RGB triple per sheet cell.')
    flat = []
    for cell in values:
        if not isinstance(cell, list) or len(cell) != 3:
            raise ValueError(f'{key} entries must be RGB triples.')
        for channel in cell:
            value = _as_int(channel, f'{key} channels must be integers 0-255.')
            if not 0 <= value <= 255:
                raise ValueError(f'{key} channels must be integers 0-255.')
            flat.append(value)
    return tuple(flat)


def _tolerance_grid(document, width, height):
    raw = document.get('tolerance')
    if raw is None:
        raise ValueError('Each angle needs a channel tolerance.')
    if isinstance(raw, list) and len(raw) == 3 and all(type(v) is int for v in raw):
        triple = raw
        if any(v < 0 or v > 255 for v in triple):
            raise ValueError('Tolerance values must be between 0 and 255.')
        return tuple(triple * (width * height))
    if not isinstance(raw, list) or len(raw) != width * height:
        raise ValueError('Tolerance must be one triple or one triple per cell.')
    flat = []
    for cell in raw:
        if not isinstance(cell, list) or len(cell) != 3:
            raise ValueError('Tolerance entries must be channel triples.')
        for channel in cell:
            value = _as_int(channel, 'Tolerance channels must be integers.')
            if not 0 <= value <= 255:
                raise ValueError('Tolerance values must be between 0 and 255.')
            flat.append(value)
    return tuple(flat)


def _sample_grid(document, width, height):
    table = document.get('samples')
    if not isinstance(table, list) or len(table) != width * height:
        raise ValueError('Each angle needs one sampling entry per target cell.')
    grid = []
    for index, entries in enumerate(table):
        tx, ty = index % width, index // width
        if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_SAMPLES:
            raise ValueError(f'Cell ({tx},{ty}) needs 1-{MAX_SAMPLES} samples.')
        cell_samples = []
        seen = set()
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError('Each sample must be an object.')
            x = _as_int(entry.get('x'), 'Sample coordinates must be integers.')
            y = _as_int(entry.get('y'), 'Sample coordinates must be integers.')
            weight = _as_int(entry.get('weight'), 'Sample weights must be integers.')
            if not MIN_WEIGHT <= weight <= MAX_WEIGHT:
                raise ValueError(f'Sample weights must be {MIN_WEIGHT}-{MAX_WEIGHT}.')
            if max(abs(x - tx), abs(y - ty)) > 1:
                raise ValueError(f'Sample for ({tx},{ty}) must stay within a 3×3 window.')
            if (x, y) in seen:
                raise ValueError('Duplicate paper position in one sampling entry.')
            seen.add((x, y))
            cell_samples.append(Sample(x, y, weight))
        grid.append(tuple(cell_samples))
    return tuple(grid)


def _angle(document, width, height, label):
    if not isinstance(document, dict):
        raise ValueError(f'Angle {label} must be an object.')
    target = _rgb_grid(document, 'target', width, height)
    tolerances = _tolerance_grid(document, width, height)
    samples = _sample_grid(document, width, height)
    return Angle(target, tolerances, samples)


def parse_order(document):
    if not isinstance(document, dict):
        raise ValueError('Work order must be an object.')
    width, height = _grid_dimensions(document)
    paper = document.get('paper', 'white')
    if not isinstance(paper, str) or paper not in PAPERS:
        raise ValueError('Unknown paper stock.')
    offset = document.get('offset', [0, 0])
    if (not isinstance(offset, list) or len(offset) != 2
            or any(type(value) is not int or abs(value) > LIMIT for value in offset)):
        raise ValueError('Plate offset must be two integers within sheet bounds.')
    angles_raw = document.get('angles')
    if not isinstance(angles_raw, list) or len(angles_raw) != ANGLE_COUNT:
        raise ValueError('Provide exactly two viewing angles.')
    angles = tuple(_angle(angle, width, height, i) for i, angle in enumerate(angles_raw))
    return WorkOrder(width, height, paper, tuple(offset), angles)
