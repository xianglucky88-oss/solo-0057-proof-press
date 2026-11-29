"""Press model for a single binary black plate behind a lenticular lens.

The plate carries one bit per paper cell (full black ink vs. bare paper). On
press it is shifted by a whole-cell offset: ink moved past the sheet edge is
lost and the cells it vacates read as bare paper. Each viewing angle samples
the registered sheet through weighted paper positions; the observed cell is
their weight-proportional per-channel average, rounded only after mixing.
"""

from .density import INK_RESPONSE
from .lenticular_rounding import allowed_black_weight, round_mix
from .paper import PAPERS
from .registration import move_plane

INK_PLANE = 3  # the black (K) entry of the shared ink response table


def ink_color(paper):
    """Solid black-ink RGB on the given paper, using the shared K response."""
    response = INK_RESPONSE[INK_PLANE]
    return tuple(round(paper[channel] * response[channel]) for channel in range(3))


def register(plate, width, height, offset):
    """Shift the pre-registration plate; out-of-edge ink is discarded."""
    dx, dy = offset
    shifted = move_plane(plate, width, height, dx, dy)
    return bytes(255 if value == 255 else 0 for value in shifted)


def _is_ink(registered, width, height, x, y):
    if x < 0 or y < 0 or x >= width or y >= height:
        return False  # nothing prints beyond the sheet: treated as bare paper
    return registered[y * width + x] == 255


def observe(order, registered, paper, ink):
    """Rounded RGB proof grids for both viewing angles."""
    width, height = order.width, order.height
    proofs = []
    for angle in order.angles:
        pixels = bytearray(width * height * 3)
        for cell, samples in enumerate(angle.samples):
            total = sum(sample.weight for sample in samples)
            black = 0
            for sample in samples:
                if _is_ink(registered, width, height, sample.x, sample.y):
                    black += sample.weight
            for channel in range(3):
                pixels[cell * 3 + channel] = round_mix(
                    paper[channel], ink[channel], black, total)
        proofs.append(bytes(pixels))
    return proofs


def build_constraints(order):
    """Turn the sampling tables and targets into weighted-sum intervals.

    Each constraint bounds the total ink weight seen by one target cell:
    ``lo <= sum(weight_i * plate_var_i) <= hi``. Variables index the
    *pre-registration* plate that is actually delivered. A registered sheet
    cell ``(x, y)`` carries ink from plate cell ``(x - dx, y - dy)`` after the
    press offset ``(dx, dy)``; positions the shift pushes off the sheet have no
    backing plate cell and stay bare paper. An impossible cell yields an empty
    interval so the caller can report no solution.
    """
    paper = PAPERS[order.paper]
    ink = ink_color(paper)
    width, height = order.width, order.height
    dx, dy = order.offset
    constraints = []
    for angle_index, angle in enumerate(order.angles):
        for cell, samples in enumerate(angle.samples):
            terms = []
            total = 0
            for sample in samples:
                total += sample.weight
                # Off-sheet sampling points never carry ink: the lens sees no
                # paper there, so they stay bare paper and bind no variable.
                if not (0 <= sample.x < width and 0 <= sample.y < height):
                    continue
                plate_x = sample.x - dx
                plate_y = sample.y - dy
                if 0 <= plate_x < width and 0 <= plate_y < height:
                    terms.append((plate_y * width + plate_x, sample.weight))
            lo, hi = 0, total
            for channel in range(3):
                target = angle.target[cell * 3 + channel]
                tolerance = angle.tolerances[cell * 3 + channel]
                channel_lo, channel_hi = allowed_black_weight(
                    paper[channel], ink[channel], total, target, tolerance)
                lo, hi = max(lo, channel_lo), min(hi, channel_hi)
            constraints.append({
                'terms': terms, 'lo': lo, 'hi': hi,
                'angle': angle_index, 'cell': cell, 'total': total})
    return constraints, order.cells


def paper_rgb(name):
    return PAPERS[name]
