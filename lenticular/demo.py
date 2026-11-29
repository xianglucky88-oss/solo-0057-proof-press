"""Deterministic built-in work order so the station is usable without files."""
from types import SimpleNamespace

from .proof import register_plate, round_half_even
from .workorder import Sample, parse_order


def _mix(order, samples, inked):
    color = []
    for channel in range(3):
        paper, ink = order.paper[channel], order.ink[channel]
        numerator = denominator = 0
        for sample in samples:
            base = ink if inked[sample.y * order.width + sample.x] else paper
            numerator += sample.w * base
            denominator += sample.w
        color.append(round_half_even(numerator, denominator))
    return color


def build_demo_order():
    width, height = 10, 8
    offset = [1, 1]
    paper = (248, 246, 240)
    ink = (30, 32, 36)

    # A diagonal band plate, kept only as the source of realistic targets.
    # Keep ink inside the plate region that survives the shift so every inked
    # paper cell the samples see is controllable.
    source = bytearray(width * height)
    for y in range(height):
        for x in range(width):
            if (x + y) % 4 in (0, 1) and 1 <= x < width - 1 and 1 <= y < height - 1:
                source[y * width + x] = 1
    sketch = SimpleNamespace(width=width, height=height, paper=paper, ink=ink,
                             dx=offset[0], dy=offset[1])
    inked = register_plate(sketch, source)

    def neighbors(x, y, direction):
        points = [Sample(x, y, 4)]
        nx, ny = x + direction[0], y + direction[1]
        if 0 <= nx < width and 0 <= ny < height:
            points.append(Sample(nx, ny, 2))
        return points

    document = {
        'width': width, 'height': height, 'paper': list(paper),
        'ink': list(ink), 'offset': offset, 'angles': [],
    }
    for direction in ((1, 0), (0, 1)):
        samples = []
        target = []
        for y in range(height):
            for x in range(width):
                points = neighbors(x, y, direction)
                samples.append(points)
                target.extend(_mix(sketch, points, inked))
        document['angles'].append({
            'target': target, 'tolerance': 5,
            'samples': [[{'x': s.x, 'y': s.y, 'w': s.w} for s in entry] for entry in samples],
        })
    return document
