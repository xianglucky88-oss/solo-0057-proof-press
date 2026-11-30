"""Calibrated plate making and preview through the same proof entry.

Unlike the continuous-tone path, plate values come exclusively from zero
and the amounts actually measured for the chosen paper.  The solver picks
the measurable combination that reproduces each flattened target color,
the registration offsets still apply, and the composite preview is
recomputed from the delivered plates with measured transmittance factors.
"""
from .alpha import flatten_to_white
from .calibration import PLATES, Solver, composite_calibrated
from .coverage import coverage
from .output import payload
from .png import encode_png
from .registration import move_plane

GAMUT_ALARM = (224, 49, 49)

# Solver tables are expensive to build and depend only on the calibration
# record and ink limit, so reuse them across proofs with the same setup.
_SOLVER_CACHE = {}
_SOLVER_ORDER = []
_SOLVER_CACHE_LIMIT = 8


def get_solver(calibration, record_id, ink_limit):
    key = (record_id, round(ink_limit, 6))
    solver = _SOLVER_CACHE.get(key)
    if solver is None:
        solver = Solver(calibration, ink_limit)
        _SOLVER_CACHE[key] = solver
        _SOLVER_ORDER.append(key)
        if len(_SOLVER_ORDER) > _SOLVER_CACHE_LIMIT:
            _SOLVER_CACHE.pop(_SOLVER_ORDER.pop(0), None)
    return solver


def calibrated_proof(raster, settings, calibration, record_id, save=None):
    solver = get_solver(calibration, record_id, settings.ink)
    width, height = raster.width, raster.height
    plates = [bytearray(width * height) for _ in PLATES]
    reachable = bytearray(width * height)
    cache = {}
    unreachable, worst = 0, 0
    for index in range(width * height):
        rgba = raster.rgba[index * 4:index * 4 + 4]
        target = tuple(round(channel * 255) for channel in flatten_to_white(rgba))
        result = cache.get(target)
        if result is None:
            result = solver.search(target)
            cache[target] = result
        amounts, _predicted, in_gamut, residual = result
        for plane, amount in enumerate(amounts):
            plates[plane][index] = amount
        reachable[index] = 1 if in_gamut else 0
        if not in_gamut:
            unreachable += 1
            worst = max(worst, residual)

    registered = [move_plane(plate, width, height, *settings.offsets[plane])
                  for plane, plate in enumerate(plates)]
    # The locator is aligned to the source pixels and marks each target color
    # the measured record cannot reach within two gray levels, so the operator
    # can find the corresponding region on the proof.
    gamut = bytearray(width * height * 3)
    for index, flag in enumerate(reachable):
        gamut[index * 3:index * 3 + 3] = (
            bytes((127, 127, 127)) if flag else bytes(GAMUT_ALARM))
    images = {
        'proof': encode_png(width, height,
                            composite_calibrated(registered, calibration)),
        'gamut': encode_png(width, height, gamut),
    }
    for name, plate in zip(PLATES, registered):
        inverse = bytes(255 - value for value in plate)
        images[name] = encode_png(width, height, inverse, color=False)

    metrics = {
        'coverage': coverage(registered),
        'calibration': {
            'id': record_id,
            'paper': calibration.paper,
            'blank': list(calibration.blank),
            'unreachable': unreachable,
            'pixels': width * height,
            'worst_residual': worst,
            'combinations': len(solver.entries),
        },
    }
    output = payload(images, metrics)
    output['calibration'] = {'id': record_id, 'paper': calibration.paper}
    if save is not None:
        output['job'] = save(output)
    return output
