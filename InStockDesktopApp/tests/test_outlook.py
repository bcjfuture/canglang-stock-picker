from dataclasses import replace
from unittest import TestCase

from instock_app.outlook import diagnose
from instock_app.patterns import detect


def bars(prices):
    return [dict(day=str(i),o=x,c=x,h=x+.1,l=x-.1) for i,x in enumerate(prices)]


def peaks(right=20):
    points = [10, 20, 14, right, 12]
    return bars([a+(b-a)*i/4 for a,b in zip(points,points[1:]) for i in range(4)] + [12])


class OutlookTest(TestCase):
    def test_direction_even_without_shapes(self):
        for seq, title in [(range(1,26),"看多"),(range(25,0,-1),"看空")]:
            rows = bars(seq)
            self.assertFalse(detect(rows))
            self.assertEqual(diagnose(rows).title, title)

    def test_no_evidence(self):
        self.assertEqual(diagnose([]).direction,0)
        self.assertEqual(diagnose(bars([2]*25)).direction,0)
        rows = bars(range(10,30))
        rows[-1]["c"] = None
        self.assertEqual(diagnose(rows).direction,0)

    def test_conflict(self):
        rows = bars([10]*14 + [20,19,18,17,16,15])
        result = diagnose(rows)
        self.assertTrue(result.mixed)
        self.assertEqual(result.title,"偏空")
        opposite=diagnose(bars([20]*14 + [10,11,12,13,14,15]))
        self.assertEqual(opposite.title,"偏多")

    def test_sensitive_expands_but_does_not_vote(self):
        rows=peaks(18.3)
        self.assertFalse(detect(rows,False))
        matches=detect(rows)
        self.assertTrue(matches[0].candidate)
        self.assertEqual(diagnose(rows,matches),diagnose(rows))

    def test_strict_stays_first(self):
        rows=peaks()
        strict=detect(rows,False)[0]
        self.assertEqual(strict,detect(rows)[0])
        self.assertFalse(strict.candidate)
        self.assertIn("形态向下",diagnose(rows,[strict]).detail)
        self.assertEqual(diagnose(rows,[strict],True),diagnose(rows))
        self.assertEqual(diagnose(rows,[strict]*3),diagnose(rows,[strict]))

    def test_unconfirmed_or_expired_does_not_vote(self):
        rows=peaks()
        p=detect(rows)[0]
        for match in [replace(p,status="突破失效"),replace(p,event=2),
                      replace(p,status="形成中",event=None)]:
            self.assertEqual(diagnose(rows,[match]),diagnose(rows))
