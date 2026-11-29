"""Randomized solver validation against exhaustive enumeration on small grids."""
import itertools
import random
import sys

sys.path.insert(0, '/workspace')

from lenticular.proof import proof
from lenticular.solver import Infeasible, solve
from lenticular.workorder import parse_order

random.seed(2026)


def brute(order):
    best = None
    for bits in itertools.product((0, 1), repeat=order.cells):
        reports, _ = proof(order, bytearray(bits))
        if all(r['failures'] == 0 for r in reports):
            count = sum(bits)
            if best is None or count < best:
                best = count
    return best


def random_order(width, height, offset):
    paper = [random.randint(180, 250) for _ in range(3)]
    ink = [random.randint(0, 90) for _ in range(3)]
    angles = []
    for _ in range(2):
        target, samples = [], []
        for y in range(height):
            for x in range(width):
                neighbors = [(x, y)]
                for nx, ny in ((x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1)):
                    if 0 <= nx < width and 0 <= ny < height and random.random() < 0.5:
                        neighbors.append((nx, ny))
                points = [{'x': nx, 'y': ny, 'w': random.randint(1, 16)} for nx, ny in neighbors]
                samples.append(points)
                target.extend([random.randint(0, 255) for _ in range(3)])
        angles.append({'target': target, 'tolerance': random.choice([0, 4, 12, 30, 60]),
                       'samples': samples})
    return {'width': width, 'height': height, 'paper': paper, 'ink': ink,
            'offset': list(offset), 'angles': angles}


trials = 120
mismatches = 0
for trial in range(trials):
    width, height = random.choice([(2, 2), (3, 2), (3, 3), (4, 2)])
    offset = (random.choice([0, 1, -1]), random.choice([0, 1, -1]))
    doc = random_order(width, height, offset)
    order = parse_order(doc)
    expected = brute(order)
    try:
        plate, stats = solve(order)
        solver_feasible = True
    except Infeasible:
        plate, solver_feasible = None, False
    except Exception as error:  # noqa: BLE001 - report any other solver crash
        print(f'trial {trial}: solver raised {error!r}')
        mismatches += 1
        continue
    if expected is None:
        if solver_feasible:
            print(f'trial {trial}: solver found a plate but brute force found none')
            mismatches += 1
        continue
    if not solver_feasible:
        print(f'trial {trial}: solver reported infeasible but brute force found {expected}')
        mismatches += 1
        continue
    reports, _ = proof(order, plate)
    feasible = all(r['failures'] == 0 for r in reports)
    if not feasible or sum(plate) != expected:
        print(f'trial {trial}: solver black={sum(plate)} feasible={feasible} brute={expected}')
        mismatches += 1

print(f'ran {trials} random trials, mismatches={mismatches}')
sys.exit(1 if mismatches else 0)
