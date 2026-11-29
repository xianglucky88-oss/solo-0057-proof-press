"""Cross-check the bounded-flow dot assignment against an independent DP."""
import random
import sys
import time
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from press.ink_zone import (apply_screen_zone, apply_continuous_zone,
                            parse_zone, zone_indices, build_masks, FULL_INK)
from press.separation import separate_raw, limit_planes
from press.stage import finish_plates
from press.raster import Raster


def make_zone(width, height, cap, fine):
    return parse_zone({'rect': [0, 0, width, height], 'cap': cap,
                       'fine': fine}, width, height)


def dp_feasible(variable, reference, fine_mask, indices, needs, point_cap):
    """Independent oracle: memoized DP over points and per-plate dot counts."""
    allowed = []
    for index in variable:
        black = reference[3][index] // FULL_INK
        # Outside fine points any chromatic plate may print, subject to cap.
        plates = (0, 1, 2)
        choices = [()]
        for mask in range(1, 1 << len(plates)):
            chosen = tuple(plates[b] for b in range(len(plates)) if mask & 1 << b)
            if len(chosen) + black <= point_cap:
                choices.append(chosen)
        allowed.append(choices)

    @lru_cache(maxsize=None)
    def walk(position, c, m, y):
        flows = (c, m, y)
        if position == len(variable):
            return all(needs[p][1] <= flows[p] <= needs[p][2] for p in range(3))
        for choice in allowed[position]:
            nxt = [c, m, y]
            for plate in choice:
                nxt[plate] += 1
            if walk(position + 1, *nxt):
                return True
        return False

    # Frozen pre-checks identical to the production path.
    for index in indices:
        bits = [reference[p][index] // FULL_INK for p in range(4)]
        if fine_mask[index]:
            if sum(bits) > point_cap:
                return False
        elif bits[3] > point_cap:
            return False
    return walk(0, 0, 0, 0)


def production_needs(continuous_limited, reference, fine_mask, indices, zone):
    targets = [sum(continuous_limited[p][i] for i in indices) for p in range(4)]
    variable = [i for i in indices if not fine_mask[i]]
    frozen = [0, 0, 0]
    for i in indices:
        if fine_mask[i]:
            for p in range(3):
                frozen[p] += reference[p][i] // FULL_INK
    needs = []
    for p in range(3):
        target = targets[p]
        lower = max(0, -((-(target - FULL_INK)) // FULL_INK) - frozen[p])
        upper = max(0, (target + FULL_INK) // FULL_INK - frozen[p])
        needs.append((p, lower, upper, 0))
    return needs, variable


def synthetic_case(width, height, rng, cap):
    zone = make_zone(width, height, cap, [[0, 0, 2, 1]])
    reference = [bytearray(width * height) for _ in range(4)]
    density = rng.choice((0.2, 0.45, 0.7))
    for plate in range(4):
        for i in range(width * height):
            if rng.random() < density:
                reference[plate][i] = FULL_INK
    continuous = [bytearray(width * height) for _ in range(4)]
    for plate in range(4):
        for i in range(width * height):
            continuous[plate][i] = rng.randrange(0, 256)
    return zone, reference, continuous


def main():
    rng = random.Random(42)
    width, height = 5, 4
    total = matches = 0
    for cap in (100, 200, 300, 400):
        for seed in range(30):
            total += 1
            zone, reference, continuous = synthetic_case(width, height, rng, cap)
            _, fine_mask = build_masks(zone, width, height)
            indices = list(zone_indices(zone, width))
            point_cap = int(zone.cap_bytes // FULL_INK)
            needs, variable = production_needs(
                continuous, reference, fine_mask, indices, zone)
            expect = dp_feasible(variable, reference, fine_mask, indices,
                                 needs, point_cap)
            try:
                apply_screen_zone(reference, continuous, zone, width, height)
                got = True
            except ValueError:
                got = False
            if got == expect:
                matches += 1
            else:
                print(f' MISMATCH cap={cap} seed={seed} solver={got} dp={expect}')
    print(f'exactness: {matches}/{total} solver verdicts match the DP oracle',
          flush=True)
    assert matches == total

    raster = Raster(8, 8, bytes([v for _ in range(64) for v in (10, 120, 200, 255)]))
    class Dummy:
        black = .75
        ink = 2.6
        cell = 5
        offsets = [[0, 0]] * 4
        paper = 'white'

        def __init__(self, zone):
            self.zone = zone

    settings = Dummy({'rect': [0, 0, 8, 8], 'cap': 320, 'fine': [[1, 1, 3, 2]]})
    zone = parse_zone(settings.zone, 8, 8)
    raw = separate_raw(raster, .75)
    reference = finish_plates(limit_planes(raw, 2.6), raster, settings)
    reg_raw = finish_plates(raw, raster, settings)
    limited, _, _ = apply_continuous_zone(
        [bytearray(p) for p in reg_raw], zone, 8, 8)
    final, report = apply_screen_zone(reference, limited, zone, 8, 8)
    print('small pipeline report:', report, flush=True)

    # Performance on a large zone.
    big_rng = random.Random(7)
    big = 300
    rgba = bytearray()
    for _ in range(big * big):
        rgba.extend((big_rng.randrange(256), big_rng.randrange(256),
                     big_rng.randrange(256), 255))
    big_raster = Raster(big, big, bytes(rgba))
    settings = Dummy({'rect': [0, 0, big, big], 'cap': 400,
                      'fine': [[10, 10, 40, 12]]})
    zone = parse_zone(settings.zone, big, big)
    raw = separate_raw(big_raster, .75)
    reference = finish_plates(limit_planes(raw, 2.6), big_raster, settings)
    reg_raw = finish_plates(raw, big_raster, settings)
    started = time.time()
    limited, _, _ = apply_continuous_zone(
        [bytearray(p) for p in reg_raw], zone, big, big)
    final, report = apply_screen_zone(reference, limited, zone, big, big)
    elapsed = time.time() - started
    print(f'large screen zone ({big * big} px) solved in {elapsed:.2f}s', flush=True)
    indices = list(zone_indices(zone, big))
    point_cap = int(zone.cap_bytes // FULL_INK)
    worst = max(sum(final[p][i] // FULL_INK for p in range(4)) for i in indices)
    assert worst <= point_cap, (worst, point_cap)
    for p in range(3):
        got = sum(final[p][i] for i in indices)
        target = sum(limited[p][i] for i in indices)
        assert abs(got - target) <= FULL_INK, (p, got, target)
    print('performance check passed', flush=True)


if __name__ == '__main__':
    main()
