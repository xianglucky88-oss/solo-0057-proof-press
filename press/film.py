"""Film output work orders: quarter-pixel plates for the imagesetter.

A film work order screens each separation on a fine grid with four
manufacturing cells per original pixel axis.  Screen pitch and angle keep
their paper scale, giving a baseline dot pattern on the fine grid.  The
plate is then adjusted so that every inked run on every horizontal
scanline covers at least two fine cells: 4x4 blocks that are all empty or
all ink in the baseline stay untouched, every other block keeps its inked
cell count within one of the baseline, and among the valid plates the one
with the fewest changed cells wins (ties keep as many baseline inked cells
as possible).  Plates are registered with quarter-pixel offsets, cropped
at the paper edge, and composed with a measured overprint colour for one
designated ink pair.
"""
import re

from .coverage import coverage
from .density import transmittance
from .output import payload
from .paper import PAPERS
from .png import encode_png
from .registration import move_plane
from .screen import ANGLES, screen
from .separation import PLATES

SCALE = 4  # fine cells per original pixel axis

# Byte translation tables: plate bytes are 0 (blank) or 255 (full ink).
INVERSE = bytes(255 - value for value in range(256))
BIT_MAP = tuple(bytes(255) + bytes([1 << plate]) for plate in range(4))

POP = tuple(bin(value).count('1') for value in range(16))
INF = 1 << 60

# Scanline sweep states: 0 = previous cell blank, 1 = inked run of exactly
# one cell so far, 2 = inked run of at least two cells.  _STEP[state][bit]
# gives the next state, or -1 when a one-cell run would be closed.
_STEP = ((0, 1), (-1, 2), (0, 2))


def _transition_table():
    table = []
    for state in range(81):
        digits = (state % 3, state // 3 % 3, state // 9 % 3, state // 27 % 3)
        row = []
        for bits in range(16):
            nxt = 0
            for r in range(4):
                step = _STEP[digits[r]][bits >> r & 1]
                if step < 0:
                    nxt = -1
                    break
                nxt += step * 3 ** r
            row.append(nxt)
        table.append(tuple(row))
    return tuple(table)


TRANS = _transition_table()


def _expand(plane, width, height):
    """Repeat every pixel of a separation four times per axis."""
    fine_width = width * SCALE
    expanded = bytearray(fine_width * SCALE * height)
    for y in range(height):
        source = plane[y * width:(y + 1) * width]
        row = bytearray(fine_width)
        row[0::SCALE] = source
        row[1::SCALE] = source
        row[2::SCALE] = source
        row[3::SCALE] = source
        for k in range(SCALE):
            start = (SCALE * y + k) * fine_width
            expanded[start:start + fine_width] = row
    return expanded


def baseline_plate(plane, width, height, cell, angle):
    """Screen one separation on the fine grid, pitch and angle at paper scale."""
    expanded = _expand(plane, width, height)
    return screen(expanded, width * SCALE, height * SCALE, cell * SCALE, angle)


_ISOLATED = re.compile(rb'(?<!\xff)\xff(?!\xff)')


def _problem_blocks(rows):
    """Baseline blocks holding an inked cell with blank horizontal neighbours."""
    blocks = set()
    for row in rows:
        for match in _ISOLATED.finditer(row):
            blocks.add(match.start() >> 2)
    return blocks


def optimize_plate(baseline, fine_width, fine_height):
    """Adjust a baseline plate to two-cell minimum runs, minimally.

    Returns a new plate (0/255 bytes) meeting the run-length and block
    count rules while changing as few cells as possible.
    """
    plate = bytearray(baseline)
    for y in range(0, fine_height, SCALE):
        rows = [plate[(y + k) * fine_width:(y + k + 1) * fine_width]
                for k in range(SCALE)]
        if _optimize_band(rows, fine_width):
            for k in range(SCALE):
                plate[(y + k) * fine_width:(y + k + 1) * fine_width] = rows[k]
    return plate


def _optimize_band(rows, fine_width):
    problems = sorted(_problem_blocks(rows))
    if not problems:
        return False
    clusters = []
    for block in problems:
        if clusters and block - clusters[-1][-1] <= 3:
            clusters[-1].append(block)
        else:
            clusters.append([block])
    last_block = fine_width // SCALE - 1
    for cluster in clusters:
        first = max(0, cluster[0] - 1)
        last = min(last_block, cluster[-1] + 1)
        _solve_region(rows, fine_width, first * SCALE, last * SCALE + SCALE - 1)
    return True


def _solve_region(rows, fine_width, c0, c1):
    """Exact least-change fix for one block-aligned cluster of columns.

    Dynamic programming over columns; the state is the joint scanline run
    state of the four rows plus the inked-cell count of the open block.
    Costs are lexicographic: changed cells first, removed baseline ink
    second.  Cells outside [c0, c1] stay at their baseline values.
    """
    n = c1 - c0 + 1
    r0, r1, r2, r3 = rows
    base_bits = [(r0[c] > 0) | (r1[c] > 0) << 1 | (r2[c] > 0) << 2 | (r3[c] > 0) << 3
                 for c in range(c0, c1 + 1)]
    block_sum = []
    block_live = []
    for block in range(c0 // SCALE, c1 // SCALE + 1):
        total = 0
        for row in rows:
            total += row[block * SCALE:block * SCALE + SCALE].count(255)
        block_sum.append(total)
        block_live.append(0 < total < 16)
    start = 0
    for r, row in enumerate(rows):
        prev1 = row[c0 - 1] if c0 > 0 else 0
        prev2 = row[c0 - 2] if c0 > 1 else 0
        start += (0 if not prev1 else 1 if not prev2 else 2) * 3 ** r
    end_ok = []
    for row in rows:
        last = row[c1]
        next1 = row[c1 + 1] if c1 + 1 < fine_width else 0
        next2 = row[c1 + 2] if c1 + 2 < fine_width else 0
        # A blank last cell must not orphan baseline ink just past the
        # region; a one-cell run must continue on the other side.
        end_ok.append((not (last and next1 and not next2), bool(next1), True))
    frontier = {start * 17: 0}
    parents = []
    for t in range(n):
        base = base_bits[t]
        live = block_live[t >> 2]
        allowed = range(16) if live else (base,)
        close = (t & 3) == 3
        target = block_sum[t >> 2]
        # Per-column tables: cost of each 4-bit column against the baseline.
        col_add = [(POP[bits ^ base] << 20) + POP[base & (15 ^ bits)]
                   for bits in range(16)]
        nxt = {}
        par = {}
        get = nxt.get
        for key, cost in frontier.items():
            js, partial = divmod(key, 17)
            trans = TRANS[js]
            for bits in allowed:
                state = trans[bits]
                if state < 0:
                    continue
                total = partial + POP[bits]
                if close:
                    if live and not target - 1 <= total <= target + 1:
                        continue
                    nkey = state * 17
                else:
                    nkey = state * 17 + total
                ncost = cost + col_add[bits]
                if ncost < get(nkey, INF):
                    nxt[nkey] = ncost
                    par[nkey] = (key, bits)
        if not nxt:
            raise ValueError('Film plate region has no valid screening.')
        frontier = nxt
        parents.append(par)
    best = None
    for key, cost in frontier.items():
        state = key // 17
        if all(end_ok[r][state // 3 ** r % 3] for r in range(4)):
            if best is None or cost < frontier[best]:
                best = key
    if best is None:
        raise ValueError('Film plate region has no valid screening.')
    key = best
    for t in range(n - 1, -1, -1):
        key, bits = parents[t][key]
        r0[c0 + t] = 255 if bits & 1 else 0
        r1[c0 + t] = 255 if bits >> 1 & 1 else 0
        r2[c0 + t] = 255 if bits >> 2 & 1 else 0
        r3[c0 + t] = 255 if bits >> 3 & 1 else 0


def _mask_grid(plates):
    """Per-cell ink combination (bit per plate) for the registered plates."""
    mask = int.from_bytes(plates[0].translate(BIT_MAP[0]))
    for plate in range(1, 4):
        mask |= int.from_bytes(plates[plate].translate(BIT_MAP[plate]))
    return mask.to_bytes(len(plates[0]), 'big')


def _colour_table(paper, pair, overprint):
    """Fine-cell colour for each of the sixteen ink combinations."""
    first, second = pair
    table = []
    for mask in range(16):
        if mask >> first & 1 and mask >> second & 1:
            rgb = [float(overprint[0]), float(overprint[1]), float(overprint[2])]
            others = (p for p in range(4)
                      if p != first and p != second and mask >> p & 1)
        else:
            rgb = [float(paper[0]), float(paper[1]), float(paper[2])]
            others = (p for p in range(4) if mask >> p & 1)
        for plate in others:
            for channel in range(3):
                rgb[channel] *= transmittance(plate, channel, 255)
        table.append(rgb)
    return table


def composite_fine(mask, paper, pair, overprint, width, height):
    """Paper composite: average each pixel's sixteen fine cells, round last."""
    table = _colour_table(paper, pair, overprint)
    red, green, blue = ([cell[channel] for cell in table] for channel in range(3))
    fine_width = width * SCALE
    out = bytearray(width * height * 3)
    pos = 0
    for y in range(height):
        rows = [mask[(SCALE * y + k) * fine_width:(SCALE * y + k + 1) * fine_width]
                for k in range(SCALE)]
        a, b, c, d = rows
        for x in range(width):
            i = SCALE * x
            cells = (a[i], a[i+1], a[i+2], a[i+3], b[i], b[i+1], b[i+2], b[i+3],
                     c[i], c[i+1], c[i+2], c[i+3], d[i], d[i+1], d[i+2], d[i+3])
            sr = sg = sb = 0.0
            for m in cells:
                sr += red[m]
                sg += green[m]
                sb += blue[m]
            out[pos] = round(sr / 16)
            out[pos + 1] = round(sg / 16)
            out[pos + 2] = round(sb / 16)
            pos += 3
    return out


_MASKS_BY_POP = tuple(tuple(m for m in range(16) if POP[m] == k) for k in range(5))


def coverage_fine(plates, mask):
    """Coverage re-verified on the cells actually printed on paper."""
    length = len(plates[0])
    means = [100 * sum(plate) / (255 * length) for plate in plates]
    maximum = 0.0
    for count in (4, 3, 2, 1):
        if any(bytes([m]) in mask for m in _MASKS_BY_POP[count]):
            maximum = 100.0 * count
            break
    return {'means': means, 'maximum': maximum}


def film_proof(raster, settings, plates):
    """Proof a film work order: fine plates, registration, overprint compose."""
    width, height = raster.width, raster.height
    fine_width, fine_height = width * SCALE, height * SCALE
    fine = []
    for index, plate in enumerate(plates):
        baseline = baseline_plate(plate, width, height, settings.cell, ANGLES[index])
        fine.append(optimize_plate(baseline, fine_width, fine_height))
    offsets = [(int(round(dx * SCALE)), int(round(dy * SCALE)))
               for dx, dy in settings.offsets]
    registered = [move_plane(plate, fine_width, fine_height, dx, dy)
                  for plate, (dx, dy) in zip(fine, offsets)]
    mask = _mask_grid(registered)
    order = settings.film
    images = {'proof': encode_png(width, height, composite_fine(
        mask, PAPERS[settings.paper], order.pair, order.overprint,
        width, height))}
    for name, plate in zip(PLATES, fine):
        images[name] = encode_png(fine_width, fine_height,
                                  plate.translate(INVERSE), color=False)
    metrics = {'separated': coverage(plates),
               'registered': coverage_fine(registered, mask)}
    return payload(images, metrics)
