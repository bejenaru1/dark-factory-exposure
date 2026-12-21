"""Compare indexed targets with a direct calculation over every newer release."""
import random
import unittest

from fleet import Targets, affected, impact
from validation import version


class Planner(unittest.TestCase):
    def test_equivalent_to_exhaustive_search(self):
        rng = random.Random(731)
        releases = [f"0.0.{i}" for i in range(0, 60, 2)]
        for trial in range(40):
            advisories = {}
            for aid in range(15):
                spans = []
                for _ in range(rng.randint(1, 5)):
                    lo, hi = sorted(rng.sample(range(62), 2))
                    spans.append(dict(introduced=f"0.0.{lo}" if lo else None,
                                      fixed=f"0.0.{hi}" if hi < 61 else None))
                advisories[aid] = dict(ranges=spans, severity=rng.choice([0, 10, 70, 99]),
                                       exploited_day=rng.choice([None, 0]))
            index = Targets(releases[::-1], advisories)
            matches = {v: {a for a, adv in advisories.items() if affected(adv, v)}
                       for v in releases}
            for i, current in enumerate(releases):
                exposed = matches[current]
                late = {a for a in exposed if rng.randrange(2)}
                expected = []
                for v in releases[i+1:]:
                    closed = exposed - matches[v]
                    if closed:
                        saved = sum(impact(advisories[a]) * (5 if a in late else 1)
                                    for a in closed)
                        added = sum(impact(advisories[a]) for a in matches[v] - exposed)
                        expected.append((added - saved, -len(closed), version(v), v))
                result = index.best(current, sum(index.bits[a] for a in late))
                best = min(expected, default=None)
                self.assertEqual(result, (best[0], best[1], best[3]) if best else None,
                                 (trial, current))

    def test_concentrated_ranges(self):
        releases = [f"1.0.{i}" for i in range(3000)]
        advisories = {a: dict(ranges=[dict(introduced=None, fixed=releases[-1])],
                              severity=90, exploited_day=None) for a in range(600)}
        index = Targets(releases, advisories)
        self.assertEqual(len(index.candidates), 2)
        for v in releases[:300]:
            self.assertEqual(index.best(v, 0), (-54000, -600, releases[-1]))
            self.assertEqual(index.best(v, sum(index.bits.values())), (-270000, -600, releases[-1]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
