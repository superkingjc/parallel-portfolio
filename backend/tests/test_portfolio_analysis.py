import datetime
import os
import sys
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import models
import utils


class PortfolioAnalysisTest(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite:///:memory:")
        models.Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()

    def tearDown(self):
        self.db.close()

    def _mark_actions_fresh(self, code):
        self.db.add(models.SyncState(
            key=f"corporate-actions:{code}",
            synced_at=datetime.datetime.now().isoformat(timespec="seconds"),
        ))

    def test_cash_dividend_preserves_wealth_on_ex_date(self):
        self.db.add_all([
            models.StockRawPrice(stock_code="sz000001", date="2024-01-02", close_price=10),
            models.StockRawPrice(stock_code="sz000001", date="2024-01-03", close_price=9),
            models.CorporateAction(
                stock_code="sz000001",
                ex_date="2024-01-03",
                report_date="2023-12-31",
                cash_dividend_per_share=1,
                share_ratio=0,
                description="10派10元",
            ),
        ])
        self._mark_actions_fresh("sz000001")
        self.db.commit()

        result = utils.calculate_portfolio_values(
            self.db,
            [{"name": "含分红组合", "items": [
                {"stock_code": "sz000001", "shares": 10, "start_price": 10},
            ]}],
            "20240102",
            "20240103",
        )

        series = result["series"][0]
        self.assertEqual(series["values"], [100.0, 100.0])
        self.assertEqual(series["nav"], [100.0, 100.0])
        self.assertEqual(series["metrics"]["dividend_income"], 10.0)
        self.assertAlmostEqual(series["metrics"]["total_return"], 0.0)

    def test_bonus_shares_preserve_wealth_after_price_halves(self):
        self.db.add_all([
            models.StockRawPrice(stock_code="sh600000", date="2024-01-02", close_price=10),
            models.StockRawPrice(stock_code="sh600000", date="2024-01-03", close_price=5),
            models.CorporateAction(
                stock_code="sh600000",
                ex_date="2024-01-03",
                report_date="2023-12-31",
                cash_dividend_per_share=0,
                share_ratio=1,
                description="10转10股",
            ),
        ])
        self._mark_actions_fresh("sh600000")
        self.db.commit()

        result = utils.calculate_portfolio_values(
            self.db,
            [{"name": "送转组合", "items": [
                {"stock_code": "sh600000", "shares": 10, "start_price": 10},
            ]}],
            "20240102",
            "20240103",
        )

        self.assertEqual(result["series"][0]["values"], [100.0, 100.0])

    def test_metrics_and_drawdown_use_total_wealth(self):
        metrics = utils.calculate_metrics(
            [100, 120, 90, 110],
            ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"],
        )
        self.assertAlmostEqual(metrics["total_return"], 0.1)
        self.assertAlmostEqual(metrics["max_drawdown"], -0.25)
        self.assertGreater(metrics["annualized_volatility"], 0)


if __name__ == "__main__":
    unittest.main()
