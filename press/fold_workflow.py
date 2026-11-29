"""The fold-over window work order: base plates, retouch solve and proof.

Both sides of the flat sheet are separated, screened and registered with the
existing press settings, giving one base plate set per side in flat-sheet
coordinates.  The front side is then frozen.  Only back dots inside the work
order's retouch patch may be added or removed, and the solver chooses the
retouched back plates that prove every die-cut / crease condition: through the
window the backing must match the RGB sign-off sample within tolerance, and on
every glue position the backing must carry no ink at all.

When one plate set cannot prove every condition the job is rejected with the
offending condition and window/glue landing, and the caller keeps the last
usable proof.
"""

import base64
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED

from .fold_order import parse
from .fold_render import render, verify
from .fold_solver import (ALL_COMBOS, apply, base_combos, failures_from_masks,
                          matches, optimise, palette, patch_mask)
from .geometry import backing_x, panel_issue
from .paper import PAPERS
from .png import encode_png
from .separation import PLATES, separate
from .stage import finish_plates


class FoldRejected(Exception):
    """No single plate set proves every condition; carries failure details."""

    def __init__(self, message, failures, order=None):
        super().__init__(message)
        self.failures = failures
        self.order = order


def encoded(value):
    return base64.b64encode(value).decode('ascii')


def base_plates(raster, settings):
    if settings.cell < 2:
        raise ValueError('Enable a binary screen (cell >= 2) for a fold job.')
    separated = separate(raster, settings.black, settings.ink)
    return finish_plates(separated, raster, settings)


def _collect(order, width, height, paper):
    """Build per-backing-pixel allowed masks and an explanatory tracker."""
    colours = palette(PAPERS[paper])
    allowed, tracker, geometry = {}, {}, []

    def note(index, entry, landing, backing):
        allowed[index] = allowed.get(index, ALL_COMBOS) & entry.pop('mask')
        entry['landing'] = landing
        entry['backing'] = backing
        tracker.setdefault(index, []).append(entry)

    for condition in order.conditions:
        invalid = False
        for item, rect, glue_index in (
                [('window', condition.window, None)]
                + [('glue', glue, index)
                   for index, glue in enumerate(condition.glues)]):
            issue = panel_issue(rect, condition.crease, width, height)
            if issue is not None:
                invalid = True
                geometry.append({
                    'condition': condition.index,
                    'die': list(condition.die),
                    'crease': condition.crease,
                    'item': item,
                    'glueIndex': glue_index,
                    'rect': rect.as_dict(),
                    'reason': issue['reason'],
                    'landing': issue['landing'],
                    'backing': issue['backing'],
                })
        if invalid:
            continue
        crease = condition.crease
        window = condition.window
        for j in range(window.height):
            for i in range(window.width):
                x, y = window.x + i, window.y + j
                back = backing_x(x, crease)
                target = order.signature[j * window.width + i]
                tolerance = order.tolerance[j * window.width + i]
                note(back + y * width, {
                    'condition': condition.index, 'die': list(condition.die),
                    'crease': crease, 'item': 'window',
                    'rect': window.as_dict(), 'target': target,
                    'tolerance': tolerance,
                    'mask': matches(colours, target, tolerance)},
                    [x, y], [back, y])
        for glue_index, glue in enumerate(condition.glues):
            for j in range(glue.height):
                for i in range(glue.width):
                    x, y = glue.x + i, glue.y + j
                    back = backing_x(x, crease)
                    note(back + y * width, {
                        'condition': condition.index, 'die': list(condition.die),
                        'crease': crease, 'item': 'glue', 'glueIndex': glue_index,
                        'rect': glue.as_dict(), 'target': None,
                        'mask': 1 << 0}, [x, y], [back, y])
    return allowed, tracker, geometry


def solve(front_raster, back_raster, settings, document):
    width, height = front_raster.width, front_raster.height
    if (back_raster.width, back_raster.height) != (width, height):
        raise ValueError('Both sides must share the flat-sheet dimensions.')
    order = parse(document, width, height)
    front = base_plates(front_raster, settings)
    back = base_plates(back_raster, settings)

    allowed, tracker, geometry = _collect(order, width, height, settings.paper)
    if geometry:
        raise FoldRejected(
            'A window or glue position leaves the left panel or loses its '
            'right-panel backing.', geometry, order)

    patch = patch_mask(order.patch or (), width, height)
    base = base_combos(back)
    problems = failures_from_masks(allowed, base, patch, tracker)
    if problems:
        raise FoldRejected(
            'The retouch patch cannot make every window and glue condition '
            'hold on this plate set.', problems, order)

    result = optimise(allowed, base, patch, width)
    if result is None:  # defensive: unpatchable masks are caught above
        raise FoldRejected('No retouched back plate set proves every condition.',
                           [], order)
    choices, dots, _subset = result
    retouch = apply(back, choices, width)

    images = {}
    for index, name in enumerate(PLATES):
        images[f'front-{name}'] = encode_png(
            width, height, bytes(255 - value for value in front[index]), color=False)
        images[f'back-{name}'] = encode_png(
            width, height, bytes(255 - value for value in back[index]), color=False)

    conditions = []
    for condition in order.conditions:
        rgb, outline = render(front, back, condition, width, height, settings.paper)
        origin_x, origin_y, out_width, out_height = outline
        images[f'carton-{condition.index}'] = encode_png(
            out_width, out_height, rgb)
        checks = verify(rgb, outline, back, order, condition, width, height)
        conditions.append({
            'index': condition.index,
            'die': list(condition.die),
            'crease': condition.crease,
            'window': condition.window.as_dict(),
            'glue': [rect.as_dict() for rect in condition.glues],
            'origin': [origin_x, origin_y],
            'outline': {'width': out_width, 'height': out_height},
            'pass': checks['signature']['pass'] and checks['glue']['pass'],
            'signature': checks['signature'],
            'glueCheck': checks['glue'],
        })
    if not all(condition['pass'] for condition in conditions):
        failures = []
        for condition in conditions:
            if condition['pass']:
                continue
            for bad in condition['signature']['mismatches']:
                failures.append({'condition': condition['index'],
                                 'item': 'window', 'reason': 'no-match',
                                 'landing': bad['pixel']})
            for bad in condition['glueCheck']['leaks']:
                failures.append({'condition': condition['index'],
                                 'item': 'glue', 'glueIndex': bad['glue'],
                                 'reason': 'ink-under-glue',
                                 'landing': bad['pixel']})
        raise FoldRejected('The delivered plate set failed verification.',
                           failures, order)

    manifest = {
        'sheet': {'width': width, 'height': height},
        'paper': settings.paper,
        'patch': [rect.as_dict() for rect in order.patch],
        'window': order.window.as_dict(),
        'glue': [rect.as_dict() for rect in order.glues],
        'signatureSize': list(order.window_size),
        'conditions': [{'index': c['index'], 'die': c['die'],
                        'crease': c['crease'], 'window': c['window'],
                        'glue': c['glue'], 'origin': c['origin'],
                        'imageOrigin': c['origin'],
                        'outline': c['outline']} for c in conditions],
        'retouch': {'plates': retouch['plates'],
                    'dotChanges': retouch['dots'],
                    'cells': retouch['cells']},
        'note': 'Both sides stay in flat-sheet coordinates, registered; a '
                'condition image origin is its top-left folded pixel in sheet '
                'coordinates (it may be negative when the right panel '
                'protrudes); crop each carton by origin/outline.',
    }
    files = {f'{name}.png': data for name, data in images.items()}
    files['fold-order.json'] = _json_bytes(manifest)
    buffer = BytesIO()
    with ZipFile(buffer, 'w', compression=ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return {
        'images': {name: encoded(data) for name, data in images.items()},
        'conditions': conditions,
        'retouch': {'plates': retouch['plates'],
                    'plateIndexes': retouch['plateIndexes'],
                    'dotChanges': retouch['dots'],
                    'cells': retouch['cells']},
        'manifest': manifest,
        'zip': encoded(buffer.getvalue()),
    }


def _json_bytes(value):
    import json
    return json.dumps(value, separators=(',', ':')).encode()
