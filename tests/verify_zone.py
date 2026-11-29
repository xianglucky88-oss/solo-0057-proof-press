"""Verification of the rectangular ink-zone rules. Run: python3 -I tests/verify_zone.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from press.raster import Raster
from press.settings import Settings
from press.workflow import proof
from press.ink_zone import (parse_zone, apply_continuous_zone,
                            apply_screen_zone, build_masks, zone_indices)
from press.separation import separate_raw, limit_planes
from press.stage import finish_plates
from press.coverage import coverage

W = H = 24


def make_raster(colors):
    rgba = bytearray()
    for row in colors:
        for rgb in row:
            rgba.extend((*rgb, 255))
    return Raster(W, H, bytes(rgba))


def solid(color):
    return make_raster([[color] * W for _ in range(H)])


def settings(cell=0, offsets=None, cap=200, zone_rect=(4, 4, 12, 10),
             fine=((5, 5, 3, 2),), ink=260):
    return Settings(black=.75, ink=ink / 100, paper='white', cell=cell,
                    offsets=offsets or [[0, 0]] * 4,
                    zone={'rect': list(zone_rect), 'cap': cap,
                          'fine': [list(r) for r in fine]})


failures = []


def check(name, condition, detail=''):
    if condition:
        print(f'  ok  {name}')
    else:
        failures.append(f'{name} {detail}')
        print(f' FAIL {name} {detail}')


print('1. Baseline without zone is unchanged')
raster = solid((20, 30, 40))
plain = proof(raster, Settings(.75, 2.6, 'white', 0, [[0, 0]] * 4, None))
z = settings()
check('payload keys identical', set(plain['images']) == set(proof(raster, z)['images']))
# Outside the zone, plates must be byte-identical to the unlimited pipeline.
zone = parse_zone(z.zone, W, H)
raw = separate_raw(raster, .75)
limited = limit_planes(raw, 2.6)
base_printed = finish_plates(limited, raster, z)
reg_raw = finish_plates(raw, raster, z)
cont, zmask, fmask = apply_continuous_zone(reg_raw, zone, W, H)
outside_same = all(base_printed[p][i] == cont[p][i]
                   for p in range(4) for i in range(W * H) if not zmask[i])
check('outside-zone plates unchanged', outside_same)

print('2. Continuous zone: cap, K preservation, ratio, fine rejection')
dark = solid((10, 12, 16))  # heavy CMYK after 75% black generation
z = settings(cap=200)
zone = parse_zone(z.zone, W, H)
reg_raw = finish_plates(separate_raw(dark, .75), dark, z)
limited_planes, _, fine_mask = apply_continuous_zone(reg_raw, zone, W, H)
indices = list(zone_indices(zone, W))
max_total = max(sum(limited_planes[p][i] for p in range(4)) for i in indices)
check('every zone point at or below cap bytes', max_total <= round(zone.cap * 255),
      f'max={max_total} cap={round(zone.cap*255)}')
k_same = all(limited_planes[3][i] == reg_raw[3][i] for i in indices)
check('K keeps real amounts everywhere in zone', k_same)
# Ratios among chromatic plates stable (common scale) at non-fine points.
ratios_ok = True
for i in indices:
    if fine_mask[i]:
        continue
    orig = [reg_raw[p][i] for p in range(3)]
    new = [limited_planes[p][i] for p in range(3)]
    so, sn = sum(orig), sum(new)
    if so and sn:
        for a, b in zip(orig, new):
            if abs(a / so - b / sn) > 2 / max(so, 1):
                ratios_ok = False
check('chromatic ratio preserved (byte precision)', ratios_ok)
# Fine pixels over cap must be rejected.
over = solid((0, 0, 0))  # pure black: K alone = 255*0.75 ~ 191 < 200; make cap lower
z = settings(cap=150)
zone = parse_zone(z.zone, W, H)
reg_raw = finish_plates(separate_raw(over, .75), over, z)
try:
    apply_continuous_zone(reg_raw, zone, W, H)
    check('over-cap fine/K rejected', False)
except ValueError as error:
    check('over-cap fine/K rejected', 'paper point' in str(error), str(error))

print('3. Screen zone: binary, frozen K + fine, targets within one pixel')
raster = solid((40, 60, 90))
z = settings(cell=5, cap=200)
zone = parse_zone(z.zone, W, H)
raw = separate_raw(raster, .75)
globally_limited = limit_planes(raw, 2.6)
reference = finish_plates(globally_limited, raster, z)
registered_raw = finish_plates(raw, raster, z)
continuous_limited, _, fine_mask = apply_continuous_zone(
    [bytearray(p) for p in registered_raw], zone, W, H)
final, report = apply_screen_zone(reference, continuous_limited, zone, W, H)
indices = list(zone_indices(zone, W))
binary = all(final[p][i] in (0, 255) for p in range(4) for i in indices)
check('zone plates are binary', binary)
k_frozen = all(final[3][i] == reference[3][i] for i in indices)
check('zone K matches unlimited proof', k_frozen)
fine_frozen = all(final[p][i] == reference[p][i]
                  for p in range(4) for i in indices if fine_mask[i])
check('fine-type dots match unlimited proof (all plates)', fine_frozen)
point_cap = int(zone.cap * 255 // 255)
check('no point exceeds cap dot count',
      all(sum(final[p][i] // 255 for p in range(4)) <= point_cap for i in indices))
for p, name in enumerate('CMYK'):
    got = sum(final[p][i] for i in indices)
    target = sum(continuous_limited[p][i] for i in indices)
    if p < 3:
        check(f'{name} within one full-ink pixel of target',
              abs(got - target) <= 255, f'got={got} target={target}')
no_added_fine = all(final[p][i] == reference[p][i]
                    for p in range(3) for i in indices if fine_mask[i])
check('fine-type chromatic dots frozen; non-fine dots free to add or remove',
      no_added_fine)
check('report carries target and actual means',
      len(report['targetMeans']) == 4 and len(report['means']) == 4)

print('4. Screen fine point over cap is rejected with coordinates')
z = settings(cell=5, cap=100, fine=((4, 4, 12, 10),))  # whole zone marked fine
zone = parse_zone(z.zone, W, H)
try:
    apply_screen_zone(reference, continuous_limited, zone, W, H)
    check('screen over-cap fine rejected', False)
except ValueError as error:
    check('screen over-cap fine rejected', 'paper point' in str(error), str(error))

print('5. Registration changes move the judged points')
z_shift = settings(cell=5, cap=200, offsets=[[3, 2], [0, 0], [0, 0], [1, 1]])
out = proof(raster, z_shift)
check('shifted proof still emits five images', len(out['images']) == 5)
check('shifted proof includes zone report', out['coverage'].get('zone', {}).get('pixels') == 120)
# Re-run the screen internals with shift and verify cap on actual positions.
zone = parse_zone(z_shift.zone, W, H)
raw = separate_raw(raster, .75)
ref = finish_plates(limit_planes(raw, 2.6), raster, z_shift)
reg = finish_plates(raw, raster, z_shift)
cl, _, _ = apply_continuous_zone([bytearray(p) for p in reg], zone, W, H)
final, _ = apply_screen_zone(ref, cl, zone, W, H)
indices = list(zone_indices(zone, W))
check('shifted screen points respect cap',
      all(sum(final[p][i] // 255 for p in range(4)) <= point_cap for i in indices))

print('6. End-to-end error surfaces through proof()')
try:
    proof(solid((0, 0, 0)), settings(cap=150))
    check('proof refuses impossible plates', False)
except ValueError as error:
    check('proof refuses impossible plates', 'Refusing' in str(error), str(error))

print('7. Validation errors')
bad_cases = [
    ({'rect': [0, 0, 99, 99], 'cap': 200, 'fine': [[1, 1, 2, 2]]}, 'bounds'),
    ({'rect': [4, 4, 8, 8], 'cap': 50, 'fine': [[5, 5, 2, 2]]}, 'cap range'),
    ({'rect': [4, 4, 8, 8], 'cap': 200, 'fine': [[0, 0, 2, 2]]}, 'fine inside'),
    ({'rect': [4, 4, 8, 8], 'cap': 200, 'fine': []}, 'fine required'),
]
for document, label in bad_cases:
    try:
        parse_zone(document, W, H)
        check(f'validation rejects {label}', False)
    except ValueError:
        check(f'validation rejects {label}', True)

print()
if failures:
    print(f'{len(failures)} FAILURE(S)')
    for item in failures:
        print(' -', item)
    sys.exit(1)
print('ALL CHECKS PASSED')
