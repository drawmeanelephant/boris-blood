import copy
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("benchmark_budget", Path(__file__).resolve().parents[2] / "scripts/benchmark_budget.py")
budget = importlib.util.module_from_spec(spec)
spec.loader.exec_module(budget)


def pairs(ratios=None):
    ratios = ratios or [1.5] * 10
    result = []
    for i, ratio in enumerate(ratios):
        zig = {"engine": "zig", "success": True, "parity": True, "wall_seconds": 10, "peak_rss_bytes": 100}
        blood = {"engine": "blood", "success": True, "parity": True, "wall_seconds": ratio * 10, "peak_rss_bytes": 150}
        result.append([zig, blood] if i % 2 == 0 else [blood, zig])
    return result


class BudgetTests(unittest.TestCase):
    def test_paired_median_and_inclusive_limit(self):
        result = budget.evaluate(pairs([2.0] * 10))
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(result["metrics"]["wall_seconds"]["median"], 2.0)

    def test_exceeded_and_noise(self):
        self.assertEqual(budget.evaluate(pairs([2.01] * 10))["verdict"], "fail")
        self.assertEqual(budget.evaluate(pairs([1.0, 1.8] * 5))["verdict"], "inconclusive")

    def test_retry_requires_noisy_first_set_and_reason(self):
        noisy = pairs([1.0, 1.8] * 5)
        self.assertEqual(budget.evaluate_attempts([noisy])["verdict"], "inconclusive")
        self.assertEqual(budget.evaluate_attempts([noisy, pairs()], "load investigated")["verdict"], "pass")
        self.assertEqual(budget.evaluate_attempts([noisy, noisy], "load investigated")["verdict"], "inconclusive")
        with self.assertRaises(budget.InvalidSample):
            budget.evaluate_attempts([noisy, pairs()])
        with self.assertRaises(budget.InvalidSample):
            budget.evaluate_attempts([pairs(), pairs()], "retry")

    def test_reject_missing_and_invalid(self):
        for mutation in (lambda p: p.pop(), lambda p: p[0][0].pop("peak_rss_bytes"),
                         lambda p: p[0][0].update(wall_seconds=0),
                         lambda p: p[0][0].update(wall_seconds=float("nan")),
                         lambda p: p[0][0].update(wall_seconds=121),
                         lambda p: p[0][0].update(success=False),
                         lambda p: p[0][0].update(parity=False),
                         lambda p: p[0].reverse()):
            sample = copy.deepcopy(pairs())
            mutation(sample)
            with self.subTest(sample=sample), self.assertRaises(budget.InvalidSample):
                budget.evaluate(sample)


if __name__ == "__main__":
    unittest.main()
