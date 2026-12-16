import math
import unittest

from instock_app.trend import analyze, recent_pattern


def candles(prices):
    return [dict(o=p, c=p, l=p-.4, h=p+.4, vol=100) for p in prices]


class TrendTest(unittest.TestCase):
    def test_slope_and_bounds(self):
        for step, name in [(1, "上升通道"), (-1, "下降通道")]:
            rows = candles([100 + step*i for i in range(40)])
            t = analyze(rows)
            self.assertEqual(t.direction, name)
            self.assertAlmostEqual(t.slope, step)
            self.assertAlmostEqual(t.averages[5][-1], 100 + step*37)
            self.assertAlmostEqual(t.averages[20][-1], 100 + step*29.5)
            for offset, bar in enumerate(reversed(rows[:-1][-30:]), 1):
                self.assertGreaterEqual(t.top-offset*t.slope+1e-6, bar["h"])
                self.assertLessEqual(t.bottom-offset*t.slope-1e-6, bar["l"])

    def test_breakout_does_not_set_its_own_levels(self):
        prior = candles([10, 11, 10, 9]*10)
        up, down = [analyze(prior + candles([p])) for p in (15, 6)]
        self.assertEqual((up.pattern, down.pattern), ("上破压力区", "跌破支撑区"))
        self.assertEqual(up.direction, "区间震荡")
        self.assertEqual(up.resistance, down.resistance)
        self.assertEqual(up.support, down.support)
        self.assertEqual(up.top, down.top)
        self.assertGreater(len(up.resistance.touches), 1)
        self.assertTrue(all(i < 0 for i in up.resistance.touches))

    def test_volume_and_short_history(self):
        rows = candles(range(10, 24))
        rows[-1]["vol"] = 275
        self.assertAlmostEqual(analyze(rows).volume_ratio, 2.75)
        self.assertIsNone(analyze(rows).averages[20][-1])
        rows[-2]["vol"] = None
        self.assertIsNone(analyze(rows).volume_ratio)
        self.assertIsNone(analyze(rows[:11]))

    def test_no_context(self):
        self.assertIsNone(analyze([]))
        self.assertIsNone(analyze([dict(o=5, c=5, l=5, h=5)]*30))
        rows = candles(range(1, 32))
        for bad in (math.nan, None, -1, 1):
            rows[-1]["h"] = bad
            self.assertIsNone(analyze(rows))

    def test_short_term_patterns(self):
        self.assertIn("逐步下移", recent_pattern(candles([9, 8, 7])))
        self.assertIn("逐步抬升", recent_pattern(candles([7, 8, 9])))
        rows = candles([8, 8, 8])
        rows[-2].update(o=8.2, c=7.8)
        rows[-1].update(o=7.7, c=8.3)
        self.assertIn("阳线实体", recent_pattern(rows))
