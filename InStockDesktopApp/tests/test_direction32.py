import unittest
from unittest.mock import patch
from instock_app.direction import daily_outlook, features, contributions, MODELS, classify
from instock_app.settings import STRATEGIES, AppPaths
from instock_app.ui.strategy_guide import GUIDES


def series():
    return [dict(day=f"2026-01-{i+1:02}",o=10+i/20,h=11+i/20,l=9+i/20,c=10+i/20,vol=1000+i) for i in range(25)]


class DirectionTests(unittest.TestCase):
    def test_training_cutoff(self):
        for year, (date, center, sd, coef) in MODELS.items():
            self.assertLess(date, str(year))
            self.assertEqual(len(center),len(sd))
            self.assertEqual(len(coef),len(sd)+1)
            self.assertTrue(all(s>0 for s in sd))
        self.assertIsNone(contributions(features(series()),2023))

    def test_data_requirements(self):
        rows=series()
        self.assertEqual(daily_outlook(rows[:20]).title,"数据不足")
        rows[-1]["vol"]=float("nan")
        self.assertIsNone(features(rows))
        self.assertEqual(daily_outlook(rows).direction,0)

    def test_window(self):
        rows=series()
        self.assertEqual(daily_outlook(rows),daily_outlook(rows[-21:]))
        rows[-1]["day"]="2023-12-15"
        self.assertEqual(daily_outlook(rows).direction,0)

    def test_soft_signals(self):
        self.assertEqual([classify(x) for x in (-.10,-.09,.0,.09,.10)],[-1,0,0,0,1])

    def test_strength_and_sign(self):
        for score, title, sign in [(-.10,"看空",-1),(-.001,"偏空",-1),
                                   (0.,"信号持平",0),(.001,"偏多",1),(.10,"看多",1)]:
            with patch("instock_app.direction.contributions", return_value=(score,[score])):
                result=daily_outlook(series())
                self.assertEqual((result.title,result.direction),(title,sign))
                self.assertNotIn("暂不判断",result.detail)

    def test_all_guides(self):
        self.assertEqual(set(GUIDES),set(STRATEGIES))
        self.assertTrue(all(len(v[-1])==3 for v in GUIDES.values()))
        self.assertEqual(AppPaths.default().install_root.name,'CanglangDesktop3.2')
