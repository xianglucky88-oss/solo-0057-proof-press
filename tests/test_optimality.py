import itertools
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from press.lenticular import design_plate
from press.lenticular_press import build_constraints, ink_color
from press.lenticular_order import parse_order

WHITE = (250, 249, 244)
INK = ink_color(WHITE)


def random_order(width, height, rng, tol=3):
    cells = width * height
    # One shared source plate makes the two-angle order jointly feasible.
    source = [rng.randint(0, 1) for _ in range(cells)]
    angles = []
    for _ in range(2):
        samples = []
        targets = []
        for index in range(cells):
            tx, ty = index % width, index // width
            entries = []
            for dx in rng.sample(range(-1, 2), rng.randint(1, 3)):
                entries.append({'x': tx + dx, 'y': ty,
                                'weight': rng.randint(1, 16)})
            entries = entries[:5]
            samples.append(entries)
            total = sum(e['weight'] for e in entries)
            black = sum(e['weight'] for e in entries
                        if 0 <= e['x'] < width and 0 <= e['y'] < height
                        and source[e['y'] * width + e['x']])
            target = []
            for channel in range(3):
                num = WHITE[channel] * total + (INK[channel] - WHITE[channel]) * black
                target.append(round(num / total))
            targets.append(target)
        angles.append({'samples': samples, 'target': targets,
                       'tolerance': [[tol, tol, tol]] * cells})
    return {'width': width, 'height': height, 'paper': 'white',
            'offset': [0, 0], 'angles': angles}


def brute_force(document):
    order = parse_order(document)
    constraints, n = build_constraints(order)
    best = None
    for bits in itertools.product((0, 1), repeat=n):
        if all(c['lo'] <= sum(w for v, w in c['terms'] if bits[v]) <= c['hi']
               for c in constraints):
            count = sum(bits)
            if best is None or count < best:
                best = count
    return best


def main():
    rng = random.Random(20261128)
    # Optimality on exhaustive small grids.
    for trial in range(60):
        width, height = rng.choice([(2, 2), (1, 4), (4, 1)])
        document = random_order(width, height, rng)
        expected = brute_force(document)
        result = design_plate(document)
        if expected is None:
            assert result is None, (trial, 'expected no solution')
        else:
            assert result is not None, (trial, 'solver missed a solution')
            assert result['inkCells'] == expected, (
                trial, 'suboptimal', result['inkCells'], expected)
            assert result['pass'], (trial, 'reported proof fails')
    print('exhaustive optimality: 60 cases OK')

    # Performance on progressively larger feasible grids.
    for side in (8, 16, 24, 32):
        document = random_order(side, side, rng)
        start = time.perf_counter()
        result = design_plate(document)
        elapsed = time.perf_counter() - start
        assert result is not None and result['pass']
        print(f'{side}x{side}: {result["inkCells"]} ink cells in {elapsed:.3f}s')


if __name__ == '__main__':
    main()
