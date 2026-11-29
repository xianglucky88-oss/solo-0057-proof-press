"""Lenticular black-plate workbench workflow.

Two entry points share one work order and one press model:

* :func:`design_plate` solves for the binary black plate with the fewest ink
  cells that keeps every target cell of both angles inside tolerance.
* :func:`import_plate` evaluates an externally made binary plate against the
  same order and reports which target cells fail.

The downloadable plate is always the pre-registration sheet: ink reads black,
bare paper reads white.
"""

import base64
import binascii

from .lenticular_order import parse_order
from .lenticular_press import build_constraints, ink_color, observe, paper_rgb, register
from .lenticular_solver import solve
from .package import package
from .png import encode_png
from .png_decode import decode_png

INK_THRESHOLD = 128


def _plate_png(assignment, width, height):
    """Pre-registration plate: 0 (ink) renders black, bare paper white."""
    grayscale = bytes(0 if value else 255 for value in assignment)
    return encode_png(width, height, grayscale, color=False)


def _proof_png(pixels, width, height):
    return encode_png(width, height, pixels, color=True)


def _evaluate(assignment, order):
    width, height = order.width, order.height
    paper = paper_rgb(order.paper)
    ink = ink_color(paper)
    plate = bytes(255 if value else 0 for value in assignment)
    registered = register(plate, width, height, order.offset)
    proofs = observe(order, registered, paper, ink)
    angle_reports = []
    all_pass = True
    for angle_index, angle in enumerate(order.angles):
        failures = []
        for cell in range(width * height):
            channels = []
            cell_pass = True
            for channel in range(3):
                observed = proofs[angle_index][cell * 3 + channel]
                target = angle.target[cell * 3 + channel]
                tolerance = angle.tolerances[cell * 3 + channel]
                delta = observed - target
                within = abs(delta) <= tolerance
                cell_pass = cell_pass and within
                channels.append({'target': target, 'observed': observed,
                                 'tolerance': tolerance, 'delta': delta,
                                 'pass': within})
            if not cell_pass:
                failures.append({'cell': [cell % width, cell // width],
                                 'channels': channels})
        all_pass = all_pass and not failures
        angle_reports.append({'pass': not failures, 'failures': failures})
    return proofs, registered, angle_reports, all_pass


def _payload(order, assignment, proofs, angle_reports, all_pass, solved):
    width, height = order.width, order.height
    plate_png = _plate_png(assignment, width, height)
    images = {'plate': plate_png}
    for index, proof in enumerate(proofs):
        images[f'proof{index}'] = _proof_png(proof, width, height)
    return {
        'width': width,
        'height': height,
        'paper': order.paper,
        'offset': list(order.offset),
        'solved': solved,
        'pass': all_pass,
        'inkCells': sum(assignment),
        'angles': angle_reports,
        'images': {name: base64.b64encode(png).decode('ascii')
                   for name, png in images.items()},
        'zip': base64.b64encode(package(images)).decode('ascii'),
    }


def design_plate(document):
    """Solve the order and return the minimum-ink plate plus both proofs."""
    order = parse_order(document)
    constraints, variable_count = build_constraints(order)
    assignment = solve(constraints, variable_count)
    if assignment is None:
        return None
    proofs, _registered, reports, all_pass = _evaluate(assignment, order)
    return _payload(order, assignment, proofs, reports, all_pass, solved=True)


def import_plate(document):
    """Decode an external binary plate and proof it under the same order."""
    order = parse_order(document)
    encoded = document.get('plate')
    if not isinstance(encoded, str):
        raise ValueError('Provide the imported plate as base64 PNG bytes.')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError('Invalid plate image bytes.') from error
    plate_width, plate_height, gray = decode_png(raw)
    if (plate_width, plate_height) != (order.width, order.height):
        raise ValueError('Imported plate dimensions must match the work order.')
    # Grayscale 0 renders black (full ink); dark pixels count as ink cells.
    assignment = bytes(1 if value < INK_THRESHOLD else 0 for value in gray)
    proofs, _registered, reports, all_pass = _evaluate(assignment, order)
    return _payload(order, assignment, proofs, reports, all_pass, solved=False)
