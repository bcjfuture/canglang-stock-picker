from copy import deepcopy
import unittest
from instock_app.account_period import account_nav, account_return_text


def account(*values):
    return dict(curve=[dict(day=f"2026-12-{14+i}",value=v) for i,v in enumerate(values)])


class PeriodTests(unittest.TestCase):
    def test_prior_losses_do_not_affect_return(self):
        a = account(100000, 50000)
        self.assertEqual(account_nav(a), [1.0])
        self.assertEqual(account_return_text(a), "0.00%")

    def test_gains_and_losses_share_the_same_base(self):
        a = account(100000, 50000, 51000)
        self.assertEqual(account_return_text(a), "+2.00%")
        a["curve"].append(dict(day="2027-01-04", value=49500))
        before = deepcopy(a)
        for _ in range(2):
            self.assertEqual(account_return_text(a), "-1.00%")
        self.assertEqual(a, before)

    def test_missing_or_invalid_base(self):
        for a in (account(),account(600),account(600,0),account(600,None),account(600,-1),
                  dict(curve=[dict(day="2026-12-16",value=100)])):
            self.assertEqual(account_return_text(a), "—")
