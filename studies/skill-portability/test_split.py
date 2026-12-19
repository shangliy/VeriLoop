import unittest
from itertools import product

from split import scores


def omitted(on, off):
    for y, n in product((0, 1), repeat=2):
        weight = (on if y else 3 - on) * (off if n else 3 - off)
        yield weight, on - y >= off - n, y, n


class SplitTest(unittest.TestCase):
    def test_all_binary_counts(self):
        for a, b, c, d in product(range(4), repeat=4):
            local = (
                sum(w * (y if enabled else n) for w, enabled, y, n in omitted(c, d)) * 9
            )
            transfer = (
                sum(w * (c if enabled else d) for w, enabled, _, _ in omitted(a, b)) * 3
            )
            self.assertEqual(scores((a, b), (c, d)), (local, transfer, 27 * c))

    def test_holdout_excluded_from_choice(self):
        # Local succeeds only when both held-out observations are successes.
        self.assertEqual(scores((3, 0), (1, 2)), (18, 27, 27))


if __name__ == "__main__":
    unittest.main()
