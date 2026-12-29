from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import benchmark_rss_probe


class RSSProbeTests(unittest.TestCase):
    def test_comparison_never_qualifies(self):
        result = benchmark_rss_probe.interpret(100, 110, 110)
        self.assertTrue(result['time_below_sum'])
        self.assertEqual(result['qualification'], 'pending')
        self.assertFalse(benchmark_rss_probe.interpret(100, 110, 220)['time_below_sum'])

    def test_invalid_metric_is_rejected(self):
        for value in (None, 0, -1, True, 1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                benchmark_rss_probe.interpret(value, 2, 3)


if __name__ == '__main__':
    unittest.main()
