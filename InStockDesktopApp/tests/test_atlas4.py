import unittest, json, tempfile
from pathlib import Path
from unittest.mock import patch
import pandas as pd
import numpy as np
from workers import atlas as a
from instock_app.ui.studio import weekly, intraday, LocalStore
from instock_app.research import DEFAULTS, period_return


class AtlasTests(unittest.TestCase):
    def setUp(self):
        self.days = (
            pd.bdate_range("2026-08-01", periods=40).strftime("%Y-%m-%d").tolist()
        )
        self.idx = {d: {"open": 100, "close": 100} for d in self.days}
        self.z = pd.DataFrame(
            [
                (
                    d,
                    str(n).zfill(6),
                    "测试",
                    10,
                    12,
                    9,
                    10 + n / 100 + i / 100,
                    10,
                    10000,
                    200000,
                    1 + n,
                    "甲" if n <= 6 else "乙",
                    10,
                    1,
                    8,
                    10,
                    1,
                    300,
                )
                for i, d in enumerate(self.days)
                for n in range(1, 13)
            ],
            columns=a.COLS,
        )

    def test_no_future_values_in_features(self):
        z, *_ = a.features(self.z, self.days, self.idx)
        altered = self.z.copy()
        altered.loc[altered.day == self.days[-1], ["c", "growth", "flow", "vol"]] = 1
        again, *_ = a.features(altered, self.days, self.idx)
        pd.testing.assert_frame_equal(
            z[z.day < self.days[-1]], again[again.day < self.days[-1]]
        )

    def test_mature(self):
        z, *_ = a.features(self.z, self.days, self.idx)
        values = a.outcomes(z, self.days, self.idx, DEFAULTS)
        self.assertTrue(values.loc[values.day > self.days[-6], "y5"].isna().all())
        self.assertAlmostEqual(values.y5.iloc[0], period_return(10, 10.06, DEFAULTS))

    def test_cannot_enter(self):
        self.z.loc[self.z.day == self.days[1], "o"] = 11
        z, *_ = a.features(self.z, self.days, self.idx)
        values = a.outcomes(z, self.days, self.idx, DEFAULTS)
        self.assertTrue(values.loc[values.day == self.days[0], "y5"].isna().all())

    def test_gap(self):
        z, *_ = a.features(self.z[self.z.day != self.days[1]], self.days, self.idx)
        values = a.outcomes(z, self.days, self.idx, DEFAULTS)
        self.assertTrue(values.loc[values.day == self.days[0], "y3"].isna().all())

    def test_no_future_survivor_rerank(self):
        z, *_ = a.features(self.z, self.days, self.idx)
        z["key"] = a.KEYS[0]
        z["orig"] = z.code.astype(int)
        z["y5"] = 0.01
        z.loc[z.orig == 1, "y5"] = np.nan
        self.assertEqual(a.compare_weights(z)[a.KEYS[0]]["n"], 0)

    def test_data_store(self):
        z, *_ = a.features(self.z, self.days, self.idx)
        with tempfile.TemporaryDirectory() as d:
            a.persist(z, Path(d))
            data = LocalStore(Path(d))
            self.assertEqual(len(data.history("000001")), 40)
            self.assertFalse(data.history("' or 1=1"))
            q = weekly(data.history("000001"))
            self.assertEqual(len(q), 8)
            self.assertEqual(q[0]["vol"], 50000)

    def test_empty_risk(self):
        lab = dict(
            config=DEFAULTS,
            strategies={
                "k": dict(
                    account=dict(positions=[], value=100000, cash=100000, curve=[])
                )
            },
        )
        self.assertEqual(a.guard(lab)["k"]["exposure"], 0)

    def test_risk(self):
        p = dict(industry="甲", qty=100, mark=500, pending="待退出")
        lab = dict(
            config=DEFAULTS,
            strategies={
                "k": dict(
                    account=dict(
                        positions=[p],
                        value=100000,
                        cash=50000,
                        curve=[dict(value=100000, drawdown=-0.2, stale=1)],
                    )
                )
            },
        )
        self.assertEqual(len(a.guard(lab)["k"]["warnings"]), 5)

    def test_market(self):
        self.assertEqual(a.regime(10, 0, 0, 1), "极端下跌")
        self.assertEqual(a.regime(60, 0.03, -0.1, 1.3), "放量反转")

    def test_matrix(self):
        rows = pd.DataFrame(
            [
                dict(
                    day=self.days[i],
                    code="000001",
                    key=k,
                    rank=1,
                    delta=0,
                    score=50,
                    inflow_days=3,
                )
                for k in a.KEYS
                for i in range(2)
            ]
        )
        findings, matrix = a.resonance(
            rows,
            self.days[1],
            self.days[:2],
            {k: dict(records={"5": []}) for k in a.KEYS},
        )
        self.assertEqual(findings[0]["count"], 4)
        self.assertEqual(findings[0]["unique"], 1)
        self.assertEqual(findings[0]["streak"], 2)

    def test_minute_code(self):
        with self.assertRaises(ValueError):
            intraday("abc123")

    def test_5min(self):
        import io

        raw = dict(
            data=dict(
                sz000001=dict(m5=[["202612141000", "10", "10.4", "10.5", "9", "300"]])
            )
        )
        with patch(
            "instock_app.ui.studio.urlopen",
            return_value=io.BytesIO(json.dumps(raw).encode()),
        ):
            self.assertEqual(intraday("000001")[0]["day"], "2026-12-14 10:00")
