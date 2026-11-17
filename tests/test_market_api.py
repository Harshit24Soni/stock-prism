import unittest
from unittest.mock import patch, MagicMock
import pandas as pd
from fastapi.testclient import TestClient
from main import app


class TestMarketApi(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    @patch("yfinance.Ticker")
    def test_market_overview_success(self, mock_ticker_cls):
        # Create mock 5-day historical DataFrame
        dates = pd.date_range(end="2026-10-29", periods=5, freq="D")
        mock_df = pd.DataFrame(
            {
                "Open": [24000.0, 24100.0, 24150.0, 24200.0, 24250.0],
                "Close": [24050.0, 24120.0, 24180.0, 24220.0, 24300.0],
                "High": [24100.0, 24150.0, 24200.0, 24250.0, 24350.0],
                "Low": [23950.0, 24050.0, 24100.0, 24150.0, 24200.0],
                "Volume": [100000, 110000, 120000, 130000, 140000],
            },
            index=dates,
        )
        mock_instance = MagicMock()
        mock_instance.history.return_value = mock_df
        mock_ticker_cls.return_value = mock_instance

        response = self.client.get("/api/market/overview")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("indices", data)
        self.assertIn("market_status", data)
        self.assertIn(data["market_status"], ["Open", "Closed"])
        self.assertIn("market_hours_note", data)
        self.assertIn("Yahoo Finance (Delayed)", data["provider"])

        # Check calculated numbers
        self.assertGreaterEqual(len(data["indices"]), 1)
        idx = data["indices"][0]
        self.assertEqual(idx["price"], 24300.0)
        self.assertEqual(idx["previous_close"], 24220.0)
        self.assertEqual(idx["change"], 80.0)

    @patch("requests.get")
    def test_search_stocks_success(self, mock_get):
        mock_res = MagicMock()
        mock_res.status_code = 200
        mock_res.json.return_value = {
            "quotes": [
                {
                    "symbol": "JIOFIN.NS",
                    "shortname": "Jio Financial Services",
                    "exchange": "NSI",
                    "quoteType": "EQUITY",
                },
                {
                    "symbol": "JPL.NS",
                    "shortname": "Jio Platforms",
                    "exchange": "NSI",
                    "quoteType": "EQUITY",
                },
            ]
        }
        mock_get.return_value = mock_res

        response = self.client.get("/api/market/search?q=jio")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["query"], "jio")
        self.assertEqual(len(data["results"]), 2)
        # Check disambiguation hints
        jiofin = next(r for r in data["results"] if r["symbol"] == "JIOFIN.NS")
        self.assertIn("Listed on NSE/BSE", jiofin["disambiguation_hint"])

    def test_search_stocks_empty_query(self):
        response = self.client.get("/api/market/search?q=%20")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"], [])

    @patch("yfinance.Ticker")
    def test_stock_quote_success(self, mock_ticker_cls):
        dates = pd.date_range(end="2026-10-29", periods=3, freq="D")
        mock_df = pd.DataFrame(
            {
                "Open": [230.0, 235.0, 238.0],
                "Close": [232.0, 236.0, 240.0],
                "High": [233.0, 237.0, 242.0],
                "Low": [229.0, 234.0, 237.0],
                "Volume": [500000, 600000, 700000],
            },
            index=dates,
        )
        mock_instance = MagicMock()
        mock_instance.history.return_value = mock_df
        mock_instance.info = {"shortName": "Apple Inc.", "currency": "USD", "exchange": "NMS"}
        mock_ticker_cls.return_value = mock_instance

        response = self.client.get("/api/market/quote?symbol=AAPL")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["symbol"], "AAPL")
        self.assertEqual(data["name"], "Apple Inc.")
        self.assertEqual(data["price"], 240.0)
        self.assertEqual(data["previous_close"], 236.0)
        self.assertEqual(data["change"], 4.0)
        self.assertEqual(data["open"], 238.0)
        self.assertEqual(data["day_high"], 242.0)
        self.assertEqual(data["day_low"], 237.0)

    @patch("yfinance.Ticker")
    def test_stock_quote_not_found(self, mock_ticker_cls):
        mock_instance = MagicMock()
        mock_instance.history.return_value = pd.DataFrame()
        mock_instance.info = {}
        mock_ticker_cls.return_value = mock_instance

        response = self.client.get("/api/market/quote?symbol=INVALID123")
        self.assertEqual(response.status_code, 404)

    @patch("yfinance.Ticker")
    def test_stock_history_success(self, mock_ticker_cls):
        dates = pd.date_range(end="2026-10-29", periods=5, freq="D")
        mock_df = pd.DataFrame(
            {
                "Open": [100.0, 102.0, 101.0, 103.0, 105.0],
                "Close": [101.0, 103.0, 102.0, 104.0, 106.0],
                "High": [102.0, 104.0, 103.0, 105.0, 107.0],
                "Low": [99.0, 101.0, 100.0, 102.0, 104.0],
                "Volume": [1000, 1100, 1200, 1300, 1400],
            },
            index=dates,
        )
        mock_instance = MagicMock()
        mock_instance.history.return_value = mock_df
        mock_instance.info = {"shortName": "Test Co", "currency": "INR"}
        mock_ticker_cls.return_value = mock_instance

        response = self.client.get("/api/market/history?symbol=RELIANCE.NS&period=1mo")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["symbol"], "RELIANCE.NS")
        self.assertEqual(data["period"], "1mo")
        self.assertEqual(len(data["points"]), 5)
        self.assertEqual(data["points"][0]["close"], 101.0)
        self.assertEqual(data["points"][-1]["close"], 106.0)

    def test_stock_history_invalid_period(self):
        response = self.client.get("/api/market/history?symbol=RELIANCE.NS&period=invalid_period")
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()

