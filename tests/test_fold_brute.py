"""Brute-force cross-check of the exact retouch solver.

Run with: python3 -I tests/test_fold_brute.py
"""

import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from press.fold_solver import ALL_COMBOS, optimise, popcount  # noqa: E402


def brute(allowed, base, patch):
    """Exhaustively find (min plates, min dots) over independently picked combos."""
    indices = sorted(allowed)
    best = None
    def rec(position, choices):
        nonlocal best
        if position == len(indices):
            changed = 0
            plates = set()
            for index, combo in zip(indices, choices):
                difference = combo ^ base[index]
                changed += popcount(difference)
                for plate in range(4):
                    if difference >> plate & 1:
                        plates.add(plate)
            key = (len(plates), changed)
            if best is None or key < best[0]:
                best = (key, list(choices))
            return
        index = indices[position]
        if not patch[index]:
            rec(position + 1, choices + [base[index]])
            return
        for combo in range(16):
            if allowed[index] >> combo & 1:
                rec(position + 1, choices + [combo])
    limits = [1 if not patch[index] else 16 for index in indices]
    choices = []
    for index in indices:
        if not patch[index]:
            choices.append(base[index])
    # Guard against explosion: only small cases are used.
    rec(0, [])
    return best


class BruteForceTests(unittest.TestCase):
    def random_case(self, rng):
        size = rng.randint(1, 4)
        allowed, base = {}, []
        for index in range(size):
            base.append(rng.randrange(16))
            count = rng.randint(1, 4)
            mask = 0
            for _ in range(count):
                mask |= 1 << rng.randrange(16)
            allowed[index] = mask
        patch = bytearray()
        for index in range(size):
            # Must keep base admissible when frozen.
            frozen = rng.random() < 0.3
            if frozen and not (allowed[index] >> base[index]) & 1:
                allowed[index] |= 1 << base[index]
            patch.append(0 if frozen else 1)
        if not all(patch) and not all(allowed[i] >> base[i] & 1
                                      for i in range(size) if not patch[i]):
            return None
        return allowed, base, patch

    def test_matches_brute_force(self):
        rng = random.Random(20261129)
        checked = 0
        for _ in range(400):
            case = self.random_case(rng)
            if case is None:
                continue
            allowed, base, patch = case
            result = optimise(allowed, base, patch, 1)
            expected = brute(allowed, base, patch)
            if expected is None:
                self.assertIsNone(result)
                continue
            choices, cost, subset = result
            expected_key = expected[0]
            self.assertEqual(len(subset), expected_key[0],
                             (allowed, base, list(patch)))
            self.assertEqual(cost, expected_key[1],
                             (allowed, base, list(patch)))
            checked += 1
        self.assertGreater(checked, 100)


if __name__ == '__main__':
    unittest.main()
