"""Proofing workflows: solve for an optimal plate or grade an imported one."""
from .proof import proof
from .render import render_package
from .solver import Infeasible, SolverLimit, solve
from .workorder import WorkOrder


def validate_plate(order, plate):
    if not isinstance(plate, (bytes, bytearray)) or len(plate) != order.cells:
        raise ValueError(f'Imported plate must contain {order.cells} binary cells.')
    if any(value not in (0, 1) for value in plate):
        raise ValueError('Imported plate must be binary: 1 for full ink, 0 for paper.')
    return bytearray(plate)


def _package(order, plate, angle_proofs):
    images, reports = render_package(order, plate, angle_proofs)
    encoded = {name: _b64(content) for name, content in images.items()}
    total_failures = sum(report['failures'] for report in reports)
    return {
        'images': encoded,
        'plate': list(plate),
        'black': sum(plate),
        'passed': total_failures == 0,
        'reports': reports,
        'grid': {'width': order.width, 'height': order.height},
    }


def solve_order(order):
    try:
        plate, stats = solve(order)
    except Infeasible as error:
        return {'solvable': False, 'error': str(error)}
    except SolverLimit as error:
        return {'solvable': False, 'error': f'{error} Simplify the work order or raise the budget.'}
    angle_proofs, _ = proof(order, plate)
    payload = _package(order, plate, angle_proofs)
    payload['solvable'] = True
    payload['solver'] = stats
    return payload


def grade_order(order, plate):
    plate = validate_plate(order, plate)
    angle_proofs, _ = proof(order, plate)
    payload = _package(order, plate, angle_proofs)
    payload['solvable'] = payload['passed']
    payload['solver'] = None
    if not payload['passed']:
        payload['error'] = 'Imported plate has out-of-tolerance cells.'
    return payload


def _b64(content):
    from base64 import b64encode
    return b64encode(content).decode('ascii')
