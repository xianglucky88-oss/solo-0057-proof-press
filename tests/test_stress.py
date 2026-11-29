import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from press.lenticular import design_plate
from press.lenticular_press import ink_color
from press.registration import move_plane

WHITE = (250, 249, 244)
INK = ink_color(WHITE)


def order_from_source(width, height, rng, tol, offset=(0, 0), dense=False):
    cells = width * height
    source = [rng.randint(0, 1) for _ in range(cells)]
    shifted = move_plane(bytes(255 if v else 0 for v in source),
                         width, height, *offset)
    angles = []
    for angle in range(2):
        samples = []
        targets = []
        for index in range(cells):
            tx, ty = index % width, index // width
            entries = []
            if dense:
                for dx in range(-1, 2):
                    for dy in range(-1, 2):
                        entries.append({'x': tx + dx, 'y': ty + dy,
                                        'weight': rng.randint(1, 16)})
            else:
                for dx in sorted(rng.sample(range(-1, 2), rng.randint(1, 3))):
                    entries.append({'x': tx + dx, 'y': ty,
                                    'weight': rng.randint(1, 16)})
            entries = entries[:5]
            samples.append(entries)
            total = sum(e['weight'] for e in entries)
            black = sum(e['weight'] for e in entries
                        if 0 <= e['x'] < width and 0 <= e['y'] < height
                        and shifted[e['y'] * width + e['x']] == 255)
            target = []
            for channel in range(3):
                num = WHITE[channel] * total + (INK[channel] - WHITE[channel]) * black
                target.append(round(num / total))
            targets.append(target)
        angles.append({'samples': samples, 'target': targets,
                       'tolerance': [[tol, tol, tol]] * cells})
    return {'width': width, 'height': height, 'paper': 'white',
            'offset': list(offset), 'angles': angles}


def main():
    rng = random.Random(77)
    cases = [
        ('sparse tol0 64x64', 64, 0, (0, 0), False),
        ('sparse tol1 96x96', 96, 1, (0, 0), False),
        ('dense 3x3 tol0 48x48', 48, 0, (0, 0), True),
        ('offset dense 40x40', 40, 0, (2, -1), True),
        ('dense tol2 64x64', 64, 2, (0, 0), True),
    ]
    for label, side, tol, offset, dense in cases:
        document = order_from_source(side, side, rng, tol, offset, dense)
        start = time.perf_counter()
        result = design_plate(document)
        elapsed = time.perf_counter() - start
        assert result is not None and result['pass'], label
        print(f'{label}: {result["inkCells"]} ink, {elapsed:.3f}s')


if __name__ == '__main__':
    main()
