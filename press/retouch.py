"""Binary screen-film retouch for two press exposure conditions.

A film cell is either an opening (1, transmits light) or opaque (0). Blacking a
marked opening turns it opaque. The transmitted light of every cell is the sum
of the 3x3 neighbourhood opening values weighted by the recorded kernel. Cells
whose light reaches the condition threshold carry ink; the rest stay blank.
The same retouched film must hold every fine stroke at the low exposure and
keep every hole open at the high exposure.
"""
import base64
from fractions import Fraction
from itertools import combinations
from math import gcd

from .separation import PLATES, separate
from .screen import ANGLES, screen
from .registration import move_plane
from .composite import composite
from .coverage import coverage
from .png import encode_png
from .package import package
from .paper import PAPERS

KERNEL = 3
MAX_BLACK = 16
MAX_MARKS = 10000
LIMIT = 10000


def numeric(value, name):
    if type(value) not in (int, float) or isinstance(value, bool):
        raise ValueError(f'{name} must be numeric.')
    if value < 0 or value > LIMIT:
        raise ValueError(f'{name} must be between 0 and {LIMIT}.')
    fraction = Fraction(value)
    if fraction < 0:
        raise ValueError(f'{name} must be non-negative.')
    return fraction


def common_scale(values):
    scale = 1
    for value in values:
        scale = scale * value.denominator // gcd(scale, value.denominator)
    return scale


def parse_kernel(document):
    raw = document.get('weights')
    if not isinstance(raw, list) or len(raw) != KERNEL:
        raise ValueError('weights must be a 3 by 3 matrix.')
    weights = []
    for row in raw:
        if not isinstance(row, list) or len(row) != KERNEL:
            raise ValueError('weights must be a 3 by 3 matrix.')
        weights.append([numeric(cell, 'weights') for cell in row])
    return weights


def parse_cells(document, name, width, height, limit=None):
    raw = document.get(name)
    cap = limit if limit is not None else MAX_MARKS
    if not isinstance(raw, list) or len(raw) > cap:
        raise ValueError(f'{name} must be a list of at most {cap} cells.')
    cells, seen = [], set()
    for pair in raw:
        if (not isinstance(pair, list) or len(pair) != 2
                or any(type(value) is not int for value in pair)):
            raise ValueError(f'{name} cells must be integer [x, y] pairs.')
        x, y = pair
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError(f'{name} cells must lie on the film.')
        index = y * width + x
        if index in seen:
            raise ValueError(f'{name} contains a repeated cell.')
        seen.add(index)
        cells.append(index)
    return cells


def scaled_light(film, width, height, weights, scale):
    """Integer-scaled transmitted light for every cell (exact comparison).

    Off-film and opaque neighbours contribute zero; each opening adds its
    kernel weight to the nine cells around it.
    """
    integer = [[int(weight * scale) for weight in row] for row in weights]
    light = [0] * len(film)
    for index, opening in enumerate(film):
        if not opening:
            continue
        x, y = index % width, index // width
        for ky in range(KERNEL):
            ny = y + ky - 1
            if ny < 0 or ny >= height:
                continue
            for kx in range(KERNEL):
                nx = x + kx - 1
                if 0 <= nx < width:
                    light[ny * width + nx] += integer[ky][kx]
    return light


def solve_retouch(film, width, height, weights, low_threshold, high_threshold,
                  blackable, fine_cells, hole_cells):
    """Return the minimum set of openings to black, or None when impossible."""
    if any(not film[index] for index in blackable):
        raise ValueError('Only existing openings may be blacked.')
    scale = common_scale([*sum(weights, []), low_threshold, high_threshold])
    light = scaled_light(film, width, height, weights, scale)
    low_cut = int(low_threshold * scale)
    high_cut = int(high_threshold * scale)

    # kind True: fine stroke that must stay >= low_cut; kind False: hole that
    # must stay < high_cut. Every fine cell is tracked because blacking can
    # break an initially healthy stroke. Holes only lose light, so only the
    # initially clogged ones need watching.
    constraints = [[index, low_cut, True] for index in fine_cells]
    for index in hole_cells:
        if light[index] >= high_cut:
            constraints.append([index, high_cut, False])
    if not constraints:
        return []

    # A blacked opening only changes cells within one grid step; record the
    # exact light loss it imposes on each constraint it can touch.
    position = {index: bit for bit, index in enumerate(blackable)}
    affected = [[] for _ in blackable]
    for constraint_index, (index, _cut, _kind) in enumerate(constraints):
        x, y = index % width, index // width
        for ny in range(max(0, y - 1), min(height, y + 2)):
            for nx in range(max(0, x - 1), min(width, x + 2)):
                bit = position.get(ny * width + nx)
                if bit is None:
                    continue
                loss = int(weights[ny - y + 1][nx - x + 1] * scale)
                if loss:
                    affected[bit].append((constraint_index, loss))

    current = [light[index] for index, _cut, _kind in constraints]

    def holds():
        for value, (_index, cut, kind) in zip(current, constraints):
            if kind:
                if value < cut:
                    return False
            elif value >= cut:
                return False
        return True

    # Blacking only lowers light: a fine stroke already below its cut can
    # never be repaired. Clogged holes instead drive the subset search below.
    if any(kind and light[index] < cut
           for index, cut, kind in constraints):
        return None
    if holds():
        return []
    # Enumerate subsets in increasing size so the first feasible one blacks
    # the fewest openings. Each marked opening touches at most nine tracked
    # constraint cells, so recomputing a tier's light from the active set is
    # cheap; the full search spans at most 2**16 marked openings.
    count = len(blackable)
    for size in range(1, count + 1):
        for subset in combinations(range(count), size):
            for bit in subset:
                for constraint_index, loss in affected[bit]:
                    current[constraint_index] -= loss
            if holds():
                return [blackable[bit] for bit in subset]
            for bit in subset:
                for constraint_index, loss in affected[bit]:
                    current[constraint_index] += loss
    return None


def screened_plate(raster, settings, plate_index):
    plates = separate(raster, settings.black, settings.ink)
    if settings.cell < 2:
        raise ValueError('Enable a binary screen (cell >= 2) before retouch.')
    return screen(plates[plate_index], raster.width, raster.height,
                  settings.cell, ANGLES[plate_index])


def expose(film, width, height, weights, threshold):
    scale = common_scale([*sum(weights, []), threshold])
    light = scaled_light(film, width, height, weights, scale)
    cut = int(threshold * scale)
    return bytearray(255 if value >= cut else 0 for value in light)


def retouch(raster, settings, document):
    plate = document.get('plate')
    if plate not in PLATES:
        raise ValueError('Choose one of C, M, Y, K.')
    plate_index = PLATES.index(plate)
    weights = parse_kernel(document)
    low_threshold = numeric(document.get('lowThreshold'), 'lowThreshold')
    high_threshold = numeric(document.get('highThreshold'), 'highThreshold')
    if high_threshold > low_threshold:
        raise ValueError('High-exposure threshold must not exceed the low one.')
    width, height = raster.width, raster.height
    blackable = parse_cells(document, 'blackable', width, height, MAX_BLACK)
    fine_cells = parse_cells(document, 'fine', width, height)
    hole_cells = parse_cells(document, 'holes', width, height)

    base = screened_plate(raster, settings, plate_index)
    chosen = solve_retouch(base, width, height, weights, low_threshold,
                           high_threshold, blackable, fine_cells, hole_cells)
    if chosen is None:
        raise ValueError('Marked openings cannot protect both the fine '
                         'strokes and the holes; no retouch film for this job.')

    film = bytearray(base)
    for index in chosen:
        film[index] = 0

    low_plate = expose(film, width, height, weights, low_threshold)
    high_plate = expose(film, width, height, weights, high_threshold)
    separated = separate(raster, settings.black, settings.ink)
    low_registered, high_registered = [], []
    for index in range(len(PLATES)):
        if index == plate_index:
            low_plane, high_plane = low_plate, high_plate
        else:
            low_plane = high_plane = screen(
                separated[index], width, height, settings.cell, ANGLES[index])
        low_registered.append(move_plane(low_plane, width, height,
                                         *settings.offsets[index]))
        high_registered.append(move_plane(high_plane, width, height,
                                          *settings.offsets[index]))

    paper = PAPERS[settings.paper]
    # The film keeps the photographic convention: openings render white
    # (transmit light), blacked cells render black (block light).
    images = {
        'retouchFilm': encode_png(width, height, bytes(film), color=False),
        'lowPlate': encode_png(width, height,
                               bytes(255 - value for value in low_plate),
                               color=False),
        'highPlate': encode_png(width, height,
                                bytes(255 - value for value in high_plate),
                                color=False),
        'proofLow': encode_png(width, height,
                               composite(low_registered, paper)),
        'proofHigh': encode_png(width, height,
                                composite(high_registered, paper)),
    }
    metrics = {
        'low': coverage(low_registered),
        'high': coverage(high_registered),
        'blacked': len(chosen),
        'blackCells': [[index % width, index // width] for index in chosen],
        'plate': plate,
    }
    archive = {
        f'retouch-film-{plate}': images['retouchFilm'],
        f'proof-low-{plate}': images['proofLow'],
        f'proof-high-{plate}': images['proofHigh'],
    }
    encoded = {name: base64.b64encode(data).decode('ascii')
               for name, data in images.items()}
    return {'images': encoded, 'coverage': metrics,
            'zip': base64.b64encode(package(archive)).decode('ascii')}


def plate(raster, settings, document):
    plate = document.get('plate')
    if plate not in PLATES:
        raise ValueError('Choose one of C, M, Y, K.')
    plane = screened_plate(raster, settings, PLATES.index(plate))
    width, height = raster.width, raster.height
    return {
        'plate': plate,
        'width': width,
        'height': height,
        'mask': base64.b64encode(bytes(plane)).decode('ascii'),
        'image': base64.b64encode(
            encode_png(width, height, bytes(plane), color=False)).decode('ascii'),
    }
