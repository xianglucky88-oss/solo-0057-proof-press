import sys
sys.path.insert(0, '/workspace')

from lenticular.demo import build_demo_order
from lenticular.workorder import parse_order
from lenticular.workflow import solve_order, grade_order
from lenticular.solver import Infeasible
from lenticular.proof import proof, register_plate, round_half_even


def check(name, condition, detail=''):
    if not condition:
        raise AssertionError(f'FAILED: {name} {detail}')
    print(f'ok - {name}')


# 1. Demo order solves and every cell passes both angles.
doc = build_demo_order()
order = parse_order(doc)
result = solve_order(order)
check('demo solvable', result.get('solvable'), result.get('error'))
check('demo zero failures', all(r['failures'] == 0 for r in result['reports']))
check('plate length', len(result['plate']) == order.cells)
check('plate binary', set(result['plate']) <= {0, 1})
check('images present', set(result['images']) == {'plate', 'angle0', 'angle0-marked',
                                                   'angle1', 'angle1-marked'})

# 2. Independent brute force on a small order confirms optimality.
import itertools


def brute(doc):
    order = parse_order(doc)
    best = None
    best_plate = None
    for bits in itertools.product((0, 1), repeat=order.cells):
        reports, _ = proof(order, bytearray(bits))
        if all(r['failures'] == 0 for r in reports):
            count = sum(bits)
            if best is None or count < best:
                best, best_plate = count, bytearray(bits)
    return best, best_plate


small = {
    'width': 3, 'height': 2, 'paper': [240, 240, 240], 'ink': [20, 20, 20],
    'offset': [0, 0],
    'angles': [
        {'target': [240, 240, 240, 130, 130, 130, 20, 20, 20,
                    240, 240, 240, 240, 240, 240, 240, 240, 240],
         'tolerance': 12,
         'samples': [
             [{'x': 0, 'y': 0, 'w': 1}],
             [{'x': 1, 'y': 0, 'w': 1}, {'x': 2, 'y': 0, 'w': 1}],
             [{'x': 2, 'y': 0, 'w': 1}],
             [{'x': 0, 'y': 1, 'w': 1}],
             [{'x': 1, 'y': 1, 'w': 1}],
             [{'x': 2, 'y': 1, 'w': 1}],
         ]},
        {'target': [240, 240, 240, 240, 240, 240, 130, 130, 130,
                    240, 240, 240, 240, 240, 240, 240, 240, 240],
         'tolerance': 12,
         'samples': [
             [{'x': 0, 'y': 0, 'w': 2}, {'x': 1, 'y': 0, 'w': 1}],
             [{'x': 1, 'y': 0, 'w': 1}],
             [{'x': 2, 'y': 0, 'w': 1}, {'x': 2, 'y': 1, 'w': 1}],
             [{'x': 0, 'y': 1, 'w': 1}],
             [{'x': 1, 'y': 1, 'w': 1}],
             [{'x': 2, 'y': 1, 'w': 1}],
         ]},
    ],
}
order = parse_order(small)
result = solve_order(order)
check('small solvable', result.get('solvable'), result.get('error'))
best, best_plate = brute(small)
check('optimal black count', result['black'] == best, f"solver={result['black']} brute={best}")
reports, _ = proof(order, bytearray(result['plate']))
check('solver plate passes', all(r['failures'] == 0 for r in reports))

# 3. Grade accepts the optimal plate and flags a deliberately wrong one.
grade = grade_order(order, bytearray(result['plate']))
check('grade passes good plate', grade['passed'])
bad = bytearray(order.cells)  # all paper -> mid-gray targets fail
grade_bad = grade_order(order, bad)
check('grade flags bad plate', not grade_bad['passed'])
check('bad plate reports failures', sum(r['failures'] for r in grade_bad['reports']) > 0)
check('marked cell detail', any(not c['ok'] for r in grade_bad['reports'] for c in r['cells']))

# 4. Registration shift: ink moved off the paper disappears; vacated cells show paper.
shift_doc = {
    'width': 2, 'height': 2, 'paper': [250, 250, 250], 'ink': [10, 10, 10],
    'offset': [1, 0],
    'angles': [{'target': [250] * 12, 'tolerance': 0,
                'samples': [[{'x': i % 2, 'y': i // 2, 'w': 1}] for i in range(4)]},
               {'target': [250] * 12, 'tolerance': 0,
                'samples': [[{'x': i % 2, 'y': i // 2, 'w': 1}] for i in range(4)]}],
}
shift_order = parse_order(shift_doc)
plate = bytearray([1, 1, 1, 1])  # full black plate shifted right: column 0 vacated
inked = register_plate(shift_order, plate)
check('shift vacates column 0', list(inked[0::2]) == [0, 0])
check('shift keeps column 1', list(inked[1::2]) == [1, 1])
shift_result = solve_order(shift_order)
check('shifted all-paper targets solve', shift_result.get('solvable'), shift_result.get('error'))
check('shift solution uses zero black', shift_result['black'] == 0)

# 5. Impossible work order: strict tolerance incompatible with binary ink.
impossible = {
    'width': 1, 'height': 1, 'paper': [0, 0, 0], 'ink': [255, 255, 255],
    'offset': [0, 0],
    'angles': [{'target': [128, 128, 128], 'tolerance': 0,
                'samples': [[{'x': 0, 'y': 0, 'w': 1}]]},
               {'target': [128, 128, 128], 'tolerance': 0,
                'samples': [[{'x': 0, 'y': 0, 'w': 1}]]}],
}
imp = solve_order(parse_order(impossible))
check('no-solution reported', imp.get('solvable') is False and 'error' in imp)

# 6. Half-to-even rounding parity.
check('round half even down', round_half_even(5, 2) == 2)
check('round half even up', round_half_even(7, 2) == 4)
check('round exact', round_half_even(9, 3) == 3)

# 7. Weighted mixes with off-grid shift still evaluate.
edge_doc = {
    'width': 2, 'height': 2, 'paper': [100, 100, 100], 'ink': [200, 200, 200],
    'offset': [5, 5],  # entire plate moves off paper
    'angles': [{'target': [100] * 12, 'tolerance': 2,
                'samples': [[{'x': i % 2, 'y': i // 2, 'w': 3}] for i in range(4)]},
               {'target': [100] * 12, 'tolerance': 2,
                'samples': [[{'x': i % 2, 'y': i // 2, 'w': 3}] for i in range(4)]}],
}
edge_result = solve_order(parse_order(edge_doc))
check('fully off-grid plate feasible', edge_result.get('solvable'), edge_result.get('error'))

# 8. Validation errors.
for bad_doc, message in [
    ({'width': 0, 'height': 1, 'paper': [0, 0, 0], 'ink': [1, 1, 1], 'offset': [0, 0],
      'angles': []}, 'dimensions'),
    ({'width': 1, 'height': 1, 'paper': [0, 0, 0], 'ink': [1, 1, 1], 'offset': [0, 0],
      'angles': [{'target': [1, 1, 1], 'tolerance': 0,
                  'samples': [[{'x': 0, 'y': 0, 'w': 1}]]}]}, 'two angles'),
    ({'width': 1, 'height': 1, 'paper': [0, 0, 0], 'ink': [1, 1, 1], 'offset': [0, 0],
      'angles': [{'target': [1, 1, 1], 'tolerance': 0,
                  'samples': [[{'x': 0, 'y': 0, 'w': 17}]]},
                 {'target': [1, 1, 1], 'tolerance': 0,
                  'samples': [[{'x': 0, 'y': 0, 'w': 1}]]}]}, 'weight'),
]:
    try:
        parse_order(bad_doc)
        raise AssertionError(f'FAILED validation: {message}')
    except ValueError:
        print(f'ok - validation rejects {message}')

print('\nAll backend checks passed.')
