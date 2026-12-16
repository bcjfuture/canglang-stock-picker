from unittest import TestCase
from instock_app.patterns import detect


def bars(prices, steps=5):
    values = [a+(b-a)*j/steps for a,b in zip(prices, prices[1:]) for j in range(steps)]
    values.append(prices[-1])
    return [dict(day=str(i),o=v,h=v+.1,l=v-.1,c=v,vol=100) for i,v in enumerate(values)]


def mirror(rows):
    return [dict(r,o=40-r["o"],c=40-r["c"],h=40-r["l"],l=40-r["h"]) for r in rows]


class PatternTests(TestCase):
    def test_double_tops_and_bottoms(self):
        rows = bars([10, 20, 14, 20, 12])
        for series, name in [(rows,"M 型双顶"), (mirror(rows),"W 型双底")]:
            self.assertFalse(detect(series[:17]))
            waiting = detect(series[:19])[0]
            self.assertEqual((waiting.name,waiting.status),(name,"形成中"))
            signal = detect(series)[0]
            self.assertEqual(signal.status,"已确认")
            self.assertEqual(signal.event,19)
            self.assertEqual(signal.neckline, waiting.neckline)
            self.assertEqual(signal.points, waiting.points)

    def test_close_required_and_failed_break(self):
        rows = bars([10, 20, 14, 20, 15])
        rows[-1]["l"] = 12
        self.assertEqual(detect(rows)[0].status,"形成中")
        rows[-1]["c"] = 13
        self.assertEqual(detect(rows)[0].status,"已确认")
        rows.append(dict(rows[-1],day="21",c=15))
        self.assertEqual(detect(rows)[0].status,"突破失效")

    def test_invalidation(self):
        rows = bars([10,20,14,20,15])
        rows.extend([dict(rows[-1],h=23,c=22,day="21")])
        self.assertEqual(detect(rows)[0].status,"已失效")

    def test_three_extremes(self):
        for middle, names in [(24,("头肩顶","头肩底")), (20,("三重顶","三重底"))]:
            rows=bars([10,20,14,middle,15,20,12])
            for series,name in zip([rows,mirror(rows)],names):
                p=detect(series)[0]
                self.assertEqual((p.name,p.status),(name,"已确认"))
                if middle==24:
                    self.assertNotEqual(p.neckline.slope,0)

    def test_convergence(self):
        for levels, names in [
            ([12,20,10,20,14,20,17],("上升三角形","下降三角形")),
            ([12,20,10,18,12,16,14],("对称三角形","对称三角形")),
            ([12,20,10,22,16,24,22],("上升楔形","下降楔形")),
        ]:
            rows = bars(levels)
            for series,name in zip([rows,mirror(rows)],names):
                self.assertIn(name,[p.name for p in detect(series)])

    def test_no_false_pattern_on_flat_or_monotone_prices(self):
        for series in [[],bars([10,10,10,10,10]),bars([10,12,14,16,18])]:
            self.assertEqual(detect(series),[])
        rows = bars([10,20,14,20,12])
        rows[-1]["c"]=None
        self.assertEqual(detect(rows),[])
