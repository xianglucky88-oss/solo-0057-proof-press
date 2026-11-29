"""Solve per-plate registration corrections from grayscale target scans.

Each scan must keep the paper pixel size and original orientation; only
translations up to 32 px per direction and rotations up to two degrees
are supported.  A plate needs at least two readable targets whose
evidence agrees on a single rigid correction within review precision;
one cropped target per plate still leaves enough evidence.  The solved
corrections are then test-printed against the measured machine error:
marks of different plates must land within half a paper pixel, otherwise
the whole set is refused and the offending plates are named.
"""
from math import atan2, cos, degrees, hypot, sin

from .separation import PLATES
from .targets import MIN_SIZE, RADIUS, nominal_centers, template

DARK = 128              # grayscale below this reads as ink
MAX_SHIFT = 32.0        # supported translation per direction, px
MAX_ANGLE = 2.0         # supported rotation, degrees
FIT_TOLERANCE = 0.5     # px, agreement between targets of one plate
SPREAD_TOLERANCE = 0.5  # px, cross-plate mark spread on the test print


class MeasureError(ValueError):
    """A measurement set that cannot be applied, with the plates at fault."""

    def __init__(self, message, plates):
        super().__init__(message)
        self.plates = list(plates)


def _summed_area(dark, width, height):
    stride = width + 1
    table = [0] * (stride * (height + 1))
    for y in range(height):
        run, row, above = 0, y * width, y * stride
        for x in range(width):
            run += dark[row + x]
            table[above + stride + x + 1] = table[above + x + 1] + run
    return table


def _ticks_match(dark, width, mark, ox, oy):
    for pixels, expected in zip(mark.ticks, mark.pattern):
        hit = sum(1 for dx, dy in pixels if dark[(oy + dy) * width + ox + dx])
        if (hit >= 0.55 * len(pixels)) != expected:
            return False
    return True


def _ink_mass(scan, width, mark, ox, oy):
    mass = 0.0
    for dx, dy in mark.ink:
        mass += 255 - scan[(oy + dy) * width + ox + dx]
    return mass


def _peak(center, left, right):
    """Sub-sample peak of a parabola through (−1,left), (0,center), (1,right)."""
    denom = left + right - 2.0 * center
    if denom >= 0.0:
        return 0.0
    return max(-1.0, min(1.0, 0.5 * (left - right) / denom))


def _detect(scan, dark, table, stride, width, height, center, index):
    """Sub-pixel centre of one target, or None when it is cropped or absent."""
    mark = template(index)
    cx, cy = center
    lever = hypot(cx - (width - 1) / 2, cy - (height - 1) / 2) * 0.0349  # sin 2°
    reach = int(MAX_SHIFT + lever) + 2
    ink_need, guard_allow = 115.0 * len(mark.ink), 0.15 * len(mark.guard)
    low, high = 0.4 * len(mark.ink), len(mark.ink) + 340
    size = 2 * RADIUS + 1
    best = None
    for oy in range(max(RADIUS, cy - reach), min(height - RADIUS, cy + reach + 1)):
        for ox in range(max(RADIUS, cx - reach), min(width - RADIUS, cx + reach + 1)):
            x0, y0 = ox - RADIUS, oy - RADIUS
            total = (table[(y0 + size) * stride + x0 + size] - table[y0 * stride + x0 + size]
                     - table[(y0 + size) * stride + x0] + table[y0 * stride + x0])
            if not low <= total <= high:
                continue
            mass, pixels = 0.0, mark.ink
            for i in range(len(pixels)):
                dx, dy = pixels[i]
                mass += 255 - scan[(oy + dy) * width + ox + dx]
                if mass + 255 * (len(pixels) - i - 1) < ink_need:
                    break
            if mass < ink_need or not _ticks_match(dark, width, mark, ox, oy):
                continue
            stray = sum(1 for dx, dy in mark.guard if dark[(oy + dy) * width + ox + dx])
            if stray > guard_allow:
                continue
            score = mass / 255.0 - 2.0 * stray
            if best is None or score > best[0]:
                best = (score, ox, oy)
    if best is None:
        return None
    _, ox, oy = best
    if RADIUS < ox < width - 1 - RADIUS and RADIUS < oy < height - 1 - RADIUS:
        # Correlate the ink mask against darkness and interpolate the peak.
        middle = _ink_mass(scan, width, mark, ox, oy)
        dx = _peak(middle, _ink_mass(scan, width, mark, ox - 1, oy),
                   _ink_mass(scan, width, mark, ox + 1, oy))
        dy = _peak(middle, _ink_mass(scan, width, mark, ox, oy - 1),
                   _ink_mass(scan, width, mark, ox, oy + 1))
        return ox + dx, oy + dy
    sx = sy = sw = 0.0
    for dy in range(-RADIUS, RADIUS + 1):
        for dx in range(-RADIUS, RADIUS + 1):
            if dx * dx + dy * dy > RADIUS * RADIUS:
                continue
            weight = 160 - scan[(oy + dy) * width + ox + dx]
            if weight > 0:
                sx += (ox + dx) * weight
                sy += (oy + dy) * weight
                sw += weight
    if sw <= 0:
        return None
    ix, iy = mark.centroid
    return sx / sw - ix, sy / sw - iy


def _solve(pairs, origin):
    """Least-squares rigid transform (rotation about the paper centre + shift)."""
    n = len(pairs)
    mx = sum(c[0] for c, _ in pairs) / n
    my = sum(c[1] for c, _ in pairs) / n
    qx = sum(p[0] for _, p in pairs) / n
    qy = sum(p[1] for _, p in pairs) / n
    sa = sb = 0.0
    for (cx, cy), (px, py) in pairs:
        ux, uy, vx, vy = cx - mx, cy - my, px - qx, py - qy
        sa += ux * vx + uy * vy
        sb += ux * vy - uy * vx
    theta = atan2(sb, sa)
    ct, st = cos(theta), sin(theta)
    ox, oy = origin
    tx = qx - ox - (ct * (mx - ox) - st * (my - oy))
    ty = qy - oy - (st * (mx - ox) + ct * (my - oy))
    residuals = [hypot(ct * (cx - ox) - st * (cy - oy) + ox + tx - px,
                       st * (cx - ox) + ct * (cy - oy) + oy + ty - py)
                 for (cx, cy), (px, py) in pairs]
    return theta, tx, ty, residuals


def measure(width, height, scans):
    """Solve corrections for four per-plate scans, or refuse the set."""
    if width < MIN_SIZE or height < MIN_SIZE:
        raise MeasureError(f'Paper {width} × {height} is too small for registration targets.',
                           PLATES)
    centers, origin = nominal_centers(width, height), ((width - 1) / 2, (height - 1) / 2)
    solved, faults = {}, {}
    for name in PLATES:
        scan = scans[name]
        dark = bytes(1 if value < DARK else 0 for value in scan)
        table = _summed_area(dark, width, height)
        found = []
        for index, center in enumerate(centers):
            point = _detect(scan, dark, table, width + 1, width, height, center, index)
            if point is not None:
                found.append((index, center, point))
        if len(found) < 2:
            faults[name] = f'only {len(found)} of 4 targets readable'
            continue
        theta, tx, ty, residuals = _solve([(c, p) for _, c, p in found], origin)
        if max(residuals) > FIT_TOLERANCE:
            faults[name] = 'target evidence does not support one correction'
            continue
        if (abs(tx) > MAX_SHIFT + 0.5 or abs(ty) > MAX_SHIFT + 0.5
                or abs(degrees(theta)) > MAX_ANGLE + 0.05):
            faults[name] = 'placement exceeds the supported 32 px / 2° range'
            continue
        solved[name] = (theta, tx, ty, found, residuals)
    if faults:
        detail = '; '.join(f'plate {name}: {text}' for name, text in sorted(faults.items()))
        raise MeasureError('Measurement rejected — ' + detail + '.', sorted(faults))
    # Test-print the corrected plates against the measured machine error:
    # each mark must stay within half a paper pixel of the other plates.
    drift = {name: {} for name in PLATES}
    for name in PLATES:
        theta, tx, ty, found, residuals = solved[name]
        ct, st = cos(theta), sin(theta)
        for index, center, point in found:
            mx = ct * (center[0] - origin[0]) - st * (center[1] - origin[1]) + origin[0] + tx
            my = st * (center[0] - origin[0]) + ct * (center[1] - origin[1]) + origin[1] + ty
            drift[name][index] = (point[0] - mx, point[1] - my)
    spreads, worst = [], (0.0, None)
    for index in range(len(centers)):
        names = [name for name in PLATES if index in drift[name]]
        peak = 0.0
        for a in range(len(names)):
            for b in range(a + 1, len(names)):
                da, db = drift[names[a]][index], drift[names[b]][index]
                gap = hypot(da[0] - db[0], da[1] - db[1])
                peak = max(peak, gap)
                if gap > worst[0]:
                    worst = (gap, (names[a], names[b]))
        spreads.append({'id': index, 'spread': round(peak, 3)})
    if worst[0] > SPREAD_TOLERANCE:
        pair = sorted(worst[1])
        raise MeasureError('Measurement rejected — corrected marks on plates '
                           f'{pair[0]} and {pair[1]} would still print '
                           f'{worst[0]:.2f} px apart (limit 0.5 px).', pair)
    corrections, details = [], {}
    for name in PLATES:
        theta, tx, ty, found, residuals = solved[name]
        ct, st = cos(-theta), sin(-theta)
        corrections.append([round(-(ct * tx - st * ty), 3),
                            round(-(st * tx + ct * ty), 3),
                            round(-degrees(theta), 3)])
        details[name] = {'found': len(found), 'dx': round(tx, 3), 'dy': round(ty, 3),
                         'angle': round(degrees(theta), 3), 'residual': round(max(residuals), 3),
                         'targets': [{'id': index, 'x': round(point[0], 2), 'y': round(point[1], 2),
                                      'residual': round(residual, 3)}
                                     for (index, _, point), residual in zip(found, residuals)]}
    return {'corrections': corrections, 'plates': details,
            'verification': {'spread': round(worst[0], 3), 'targets': spreads}}
