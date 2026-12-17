import unittest
from unittest.mock import patch, MagicMock
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from main import app
from StockPrism.signals.models import (
    TechnicalSignalEnum,
    SignalTypeEnum,
    IndicatorValues,
    DataQuality,
    SignalConfig,
)
from StockPrism.signals.indicators import (
    calculate_sma,
    calculate_ema,
    calculate_rsi,
    calculate_macd,
    calculate_atr,
    calculate_volume_metrics,
)
from StockPrism.signals.rules import evaluate_rules
from StockPrism.signals.engine import (
    prepare_ohlcv_dataframe,
    compute_all_indicators,
    analyze_stock_signals,
)
from StockPrism.utils.tools import get_technical_signals


class TestTechnicalIndicators(unittest.TestCase):
    """Tests for pure mathematical technical indicator formulas."""

    def test_sma_calculation_known_values(self):
        # Known test series: [10, 20, 30, 40, 50]
        s = pd.Series([10.0, 20.0, 30.0, 40.0, 50.0])
        sma_3 = calculate_sma(s, 3)

        self.assertTrue(pd.isna(sma_3.iloc[0]))
        self.assertTrue(pd.isna(sma_3.iloc[1]))
        self.assertAlmostEqual(sma_3.iloc[2], 20.0)  # (10+20+30)/3
        self.assertAlmostEqual(sma_3.iloc[3], 30.0)  # (20+30+40)/3
        self.assertAlmostEqual(sma_3.iloc[4], 40.0)  # (30+40+50)/3

    def test_ema_calculation_known_values(self):
        # Known test series: 5 bars with period 3
        # alpha = 2 / (3 + 1) = 0.5
        # EMA_0 = 10 (seed)
        # EMA_1 = 0.5 * 20 + 0.5 * 10 = 15
        # EMA_2 = 0.5 * 30 + 0.5 * 15 = 22.5
        s = pd.Series([10.0, 20.0, 30.0, 40.0, 50.0])
        ema_3 = calculate_ema(s, 3)

        # Leading period - 1 values are masked as NaN
        self.assertTrue(pd.isna(ema_3.iloc[0]))
        self.assertTrue(pd.isna(ema_3.iloc[1]))
        self.assertAlmostEqual(ema_3.iloc[2], 22.5)
        # EMA_3 = 0.5 * 40 + 0.5 * 22.5 = 31.25
        self.assertAlmostEqual(ema_3.iloc[3], 31.25)
        # EMA_4 = 0.5 * 50 + 0.5 * 31.25 = 40.625
        self.assertAlmostEqual(ema_3.iloc[4], 40.625)

    def test_rsi_calculation_monotonic_sequences(self):
        # Strictly rising prices: RSI must approach 100
        rising = pd.Series([float(i * 5) for i in range(1, 30)])
        rsi_rising = calculate_rsi(rising, 14)
        latest_rising_rsi = rsi_rising.iloc[-1]
        self.assertFalse(pd.isna(latest_rising_rsi))
        self.assertEqual(latest_rising_rsi, 100.0)

        # Strictly falling prices: RSI must approach 0
        falling = pd.Series([float(100 - i * 3) for i in range(30)])
        rsi_falling = calculate_rsi(falling, 14)
        latest_falling_rsi = rsi_falling.iloc[-1]
        self.assertFalse(pd.isna(latest_falling_rsi))
        self.assertEqual(latest_falling_rsi, 0.0)

        # Constant flat prices: RSI should be 50.0
        flat = pd.Series([100.0] * 25)
        rsi_flat = calculate_rsi(flat, 14)
        self.assertEqual(rsi_flat.iloc[-1], 50.0)

    def test_macd_calculation_structure(self):
        # Create 60 bars of undulating data
        x = np.linspace(0, 10, 60)
        prices = pd.Series(100 + 10 * np.sin(x) + x)

        macd, signal, hist = calculate_macd(prices, fast=12, slow=26, signal=9)
        self.assertEqual(len(macd), 60)
        self.assertEqual(len(signal), 60)
        self.assertEqual(len(hist), 60)

        # Histogram must equal macd - signal where both are non-NaN
        valid_mask = ~macd.isna() & ~signal.isna()
        self.assertTrue(valid_mask.iloc[-1])
        diff = macd.loc[valid_mask] - signal.loc[valid_mask]
        np.testing.assert_allclose(hist.loc[valid_mask], diff, rtol=1e-5)

    def test_atr_calculation_known_values(self):
        # Constant range: High = Close + 2, Low = Close - 2
        # TR each day is 4.0
        n = 25
        c = pd.Series([100.0] * n)
        h = c + 2.0
        l = c - 2.0

        atr = calculate_atr(h, l, c, 14)
        self.assertTrue(pd.isna(atr.iloc[12]))  # Before 14 bars
        self.assertAlmostEqual(atr.iloc[13], 4.0)
        self.assertAlmostEqual(atr.iloc[-1], 4.0)

    def test_volume_metrics_calculation(self):
        # 25 bars with constant volume 100,000, last bar with 250,000
        vol = pd.Series([100000] * 24 + [250000])
        sma, ratio = calculate_volume_metrics(vol, 20)

        self.assertIsNotNone(sma)
        self.assertIsNotNone(ratio)
        # Volume SMA over last 20: 19 days of 100,000 + 1 day of 250,000 = 2,150,000 / 20 = 107,500
        expected_sma = (19 * 100000 + 250000) / 20
        self.assertAlmostEqual(sma, expected_sma)
        self.assertAlmostEqual(ratio, round(250000 / expected_sma, 2))


class TestDataQualityAndPreparation(unittest.TestCase):
    """Tests for edge cases: missing data, invalid prices, zero volumes, insufficient history."""

    def test_insufficient_history_under_20_bars(self):
        # 10 bars
        dates = pd.date_range("2026-01-01", periods=10)
        df = pd.DataFrame(
            {
                "Close": [100.0] * 10,
                "High": [105.0] * 10,
                "Low": [95.0] * 10,
                "Open": [99.0] * 10,
                "Volume": [1000] * 10,
            },
            index=dates,
        )
        clean_df, dq = prepare_ohlcv_dataframe(df)
        self.assertEqual(dq.valid_bars, 10)
        self.assertFalse(dq.has_sufficient_history_for_sma200)
        self.assertTrue(any("Insufficient data" in w for w in dq.warnings))

        indicators, _ = compute_all_indicators(clean_df, dq)
        sig, sig_type, sat, unsat, ev, ca, risks, inv = evaluate_rules(indicators, dq)
        self.assertEqual(sig, TechnicalSignalEnum.UNAVAILABLE)
        self.assertEqual(sig_type, SignalTypeEnum.DATA_INSUFFICIENT)

    def test_history_between_20_and_199_bars_omits_sma200_safely(self):
        # 50 bars: sufficient for SMA 20 and 50, but not SMA 200
        dates = pd.date_range("2026-01-01", periods=50)
        df = pd.DataFrame(
            {
                "Close": [100.0 + i for i in range(50)],
                "High": [105.0 + i for i in range(50)],
                "Low": [95.0 + i for i in range(50)],
                "Open": [99.0 + i for i in range(50)],
                "Volume": [50000] * 50,
            },
            index=dates,
        )
        clean_df, dq = prepare_ohlcv_dataframe(df)
        self.assertEqual(dq.valid_bars, 50)
        self.assertFalse(dq.has_sufficient_history_for_sma200)

        indicators, _ = compute_all_indicators(clean_df, dq)
        self.assertIsNotNone(indicators.sma_20)
        self.assertIsNotNone(indicators.sma_50)
        self.assertIsNone(indicators.sma_200)

    def test_invalid_negative_and_zero_prices_filtered(self):
        dates = pd.date_range("2026-01-01", periods=25)
        closes = [100.0] * 25
        closes[3] = -5.0  # Invalid negative price
        closes[7] = 0.0   # Invalid zero price

        df = pd.DataFrame(
            {
                "Close": closes,
                "High": [105.0] * 25,
                "Low": [95.0] * 25,
                "Open": [99.0] * 25,
                "Volume": [1000] * 25,
            },
            index=dates,
        )
        clean_df, dq = prepare_ohlcv_dataframe(df)
        # 25 total - 2 invalid = 23 valid bars
        self.assertEqual(dq.total_bars, 25)
        self.assertEqual(dq.valid_bars, 23)
        self.assertTrue(any("non-positive" in w for w in dq.warnings))

    def test_zero_volume_bars_handled_without_crash(self):
        dates = pd.date_range("2026-01-01", periods=25)
        vols = [10000] * 25
        vols[5] = 0
        vols[6] = 0

        df = pd.DataFrame(
            {
                "Close": [100.0] * 25,
                "High": [105.0] * 25,
                "Low": [95.0] * 25,
                "Open": [99.0] * 25,
                "Volume": vols,
            },
            index=dates,
        )
        clean_df, dq = prepare_ohlcv_dataframe(df)
        self.assertTrue(any("zero trading volume" in w for w in dq.warnings))

        indicators, _ = compute_all_indicators(clean_df, dq)
        self.assertEqual(indicators.current_price, 100.0)


class TestDeterministicStrategyRules(unittest.TestCase):
    """Tests evaluating deterministic strategy rules and boundaries."""

    def test_buy_candidate_bullish_alignment(self):
        dq = DataQuality(total_bars=250, valid_bars=250, has_sufficient_history_for_sma200=True)
        # Bullish setup:
        # Price 150 > EMA20(145) > SMA50(140) > SMA200(120)
        # MACD(2.5) > Signal(1.2)
        # RSI 14 = 58.0 (constructive)
        # Volume ratio = 1.3
        indicators = IndicatorValues(
            current_price=150.0,
            sma_20=146.0,
            sma_50=140.0,
            sma_200=120.0,
            ema_20=145.0,
            ema_50=138.0,
            rsi_14=58.0,
            macd=2.5,
            macd_signal=1.2,
            macd_histogram=1.3,
            atr_14=3.0,
            volume=130000,
            volume_sma_20=100000.0,
            volume_ratio=1.3,
        )
        sig, sig_type, sat, unsat, ev, ca, risks, inv = evaluate_rules(indicators, dq, prev_macd_hist=1.0)
        self.assertEqual(sig, TechnicalSignalEnum.BUY_CANDIDATE)
        self.assertEqual(sig_type, SignalTypeEnum.ENTRY_CANDIDATE)
        self.assertIn("PRICE_ABOVE_EMA20", sat)
        self.assertIn("PRICE_ABOVE_SMA50", sat)
        self.assertIn("MACD_BULLISH_CROSS", sat)
        self.assertIn("RSI_CONSTRUCTIVE_RANGE", sat)
        self.assertTrue(len(ev) >= 3)
        self.assertTrue(len(inv) >= 1)

    def test_sell_candidate_bearish_breakdown(self):
        dq = DataQuality(total_bars=250, valid_bars=250, has_sufficient_history_for_sma200=True)
        # Bearish setup:
        # Price 85 < EMA20(92) < SMA50(95)
        # MACD(-1.5) < Signal(-0.8)
        # RSI = 32.0 (bearish momentum)
        indicators = IndicatorValues(
            current_price=85.0,
            sma_20=91.0,
            sma_50=105.0,
            sma_200=100.0,
            ema_20=92.0,
            ema_50=98.0,
            rsi_14=32.0,
            macd=-1.5,
            macd_signal=-0.8,
            macd_histogram=-0.7,
            atr_14=2.5,
            volume=80000,
            volume_sma_20=100000.0,
            volume_ratio=0.8,
        )
        sig, sig_type, sat, unsat, ev, ca, risks, inv = evaluate_rules(indicators, dq)
        self.assertEqual(sig, TechnicalSignalEnum.SELL_CANDIDATE)
        self.assertEqual(sig_type, SignalTypeEnum.EXIT_SIGNAL)
        self.assertIn("MACD_BEARISH_CROSS", sat)
        self.assertIn("PRICE_ABOVE_EMA20", unsat)

    def test_hold_overbought_uptrend(self):
        dq = DataQuality(total_bars=250, valid_bars=250, has_sufficient_history_for_sma200=True)
        # Trend is strong (above SMA50 and 200), but RSI = 78 (overbought)
        # Should be HOLD (not BUY_CANDIDATE because fresh entry is risky)
        indicators = IndicatorValues(
            current_price=180.0,
            sma_20=170.0,
            sma_50=160.0,
            sma_200=140.0,
            ema_20=172.0,
            ema_50=158.0,
            rsi_14=78.0,  # Overbought
            macd=3.0,
            macd_signal=2.0,
            macd_histogram=1.0,
            atr_14=4.0,
            volume=120000,
            volume_sma_20=100000.0,
            volume_ratio=1.2,
        )
        sig, sig_type, sat, unsat, ev, ca, risks, inv = evaluate_rules(indicators, dq)
        self.assertEqual(sig, TechnicalSignalEnum.HOLD)
        self.assertEqual(sig_type, SignalTypeEnum.NEUTRAL_OBSERVATION)
        self.assertIn("RSI_OVERBOUGHT", sat)

    def test_avoid_entrenched_downtrend_death_cross(self):
        dq = DataQuality(total_bars=250, valid_bars=250, has_sufficient_history_for_sma200=True)
        # Death Cross: SMA 50(70) < SMA 200(90), Price(60) far below
        indicators = IndicatorValues(
            current_price=60.0,
            sma_20=65.0,
            sma_50=70.0,
            sma_200=90.0,
            ema_20=64.0,
            ema_50=72.0,
            rsi_14=25.0,  # deeply oversold downtrend
            macd=-4.0,
            macd_signal=-3.5,
            macd_histogram=-0.5,
            atr_14=3.5,
            volume=50000,
            volume_sma_20=80000.0,
            volume_ratio=0.6,
        )
        sig, sig_type, sat, unsat, ev, ca, risks, inv = evaluate_rules(indicators, dq)
        self.assertEqual(sig, TechnicalSignalEnum.AVOID)
        self.assertEqual(sig_type, SignalTypeEnum.NEUTRAL_OBSERVATION)
        self.assertIn("DEATH_CROSS_ALIGNMENT", sat)


class TestLookAheadBiasPrevention(unittest.TestCase):
    """Ensures calculations at bar t use only information strictly up to t."""

    def test_no_look_ahead_bias_in_moving_averages_and_rsi(self):
        np.random.seed(42)
        n = 100
        dates = pd.date_range("2025-01-01", periods=n)
        prices = pd.Series(100.0 + np.cumsum(np.random.randn(n)), index=dates)

        # Compute indicators on full series
        sma_full = calculate_sma(prices, 20)
        rsi_full = calculate_rsi(prices, 14)

        # Check at arbitrary historical bar k (e.g. k = 50)
        k = 50
        trimmed_prices = prices.iloc[: k + 1]
        sma_trimmed = calculate_sma(trimmed_prices, 20)
        rsi_trimmed = calculate_rsi(trimmed_prices, 14)

        # Values at k must be exactly equal, proving no forward data was leaked
        self.assertAlmostEqual(sma_full.iloc[k], sma_trimmed.iloc[-1], places=6)
        self.assertAlmostEqual(rsi_full.iloc[k], rsi_trimmed.iloc[-1], places=6)


class TestSignalAPIAndToolIntegration(unittest.TestCase):
    """Tests FastAPI endpoint /api/signals/analyze and LangChain tool get_technical_signals."""

    def setUp(self):
        self.client = TestClient(app)

    @patch("StockPrism.signals.engine.fetch_historical_ohlcv")
    def test_api_signals_analyze_success(self, mock_fetch):
        # 250 bars mock
        dates = pd.date_range("2025-01-01", periods=250)
        c = [100.0 + i * 0.2 for i in range(250)]
        mock_df = pd.DataFrame(
            {
                "Close": c,
                "High": [p + 2.0 for p in c],
                "Low": [p - 2.0 for p in c],
                "Open": [p - 0.5 for p in c],
                "Volume": [100000] * 250,
            },
            index=dates,
        )
        mock_fetch.return_value = (mock_df, "Mock Tech Inc")

        response = self.client.get("/api/signals/analyze?symbol=MOCK")
        self.assertEqual(response.status_code, 200)

        data = response.json()
        self.assertEqual(data["ticker"], "MOCK")
        self.assertEqual(data["company_name"], "Mock Tech Inc")
        self.assertEqual(data["strategy_version"], "1.0.0")
        self.assertIn("indicators", data)
        self.assertIn("satisfied_rules", data)
        self.assertIn("data_quality", data)
        self.assertEqual(data["data_quality"]["valid_bars"], 250)
        self.assertTrue(data["data_quality"]["has_sufficient_history_for_sma200"])
        self.assertIn("disclaimer", data)

    def test_api_signals_empty_symbol_fails(self):
        response = self.client.get("/api/signals/analyze?symbol=")
        self.assertEqual(response.status_code, 422)  # Validation error min_length=1

    @patch("StockPrism.signals.engine.fetch_historical_ohlcv")
    def test_langchain_tool_get_technical_signals(self, mock_fetch):
        dates = pd.date_range("2025-01-01", periods=60)
        c = [50.0 + i * 0.5 for i in range(60)]
        mock_df = pd.DataFrame(
            {
                "Close": c,
                "High": [p + 1.0 for p in c],
                "Low": [p - 1.0 for p in c],
                "Open": [p for p in c],
                "Volume": [50000] * 60,
            },
            index=dates,
        )
        mock_fetch.return_value = (mock_df, "Tool Test Corp")

        tool_result = get_technical_signals.invoke({"ticker": "TEST"})
        self.assertIsInstance(tool_result, dict)
        self.assertEqual(tool_result["ticker"], "TEST")
        self.assertIn("signal", tool_result)
        self.assertIn("indicators", tool_result)
        self.assertAlmostEqual(tool_result["indicators"]["current_price"], c[-1], places=2)


class TestCustomSignalConfigurations(unittest.TestCase):
    """Tests ensuring altered signal selections and parameters alter rules, summaries, and decisions."""

    def test_disabling_failing_signal_updates_decision_and_summary(self):
        dq = DataQuality(total_bars=250, valid_bars=250, has_sufficient_history_for_sma200=True)
        # Price above EMA20 & SMA50 & SMA200 and RSI=58, but MACD is bearish
        indicators = IndicatorValues(
            current_price=150.0,
            sma_20=146.0,
            sma_50=140.0,
            sma_200=120.0,
            ema_20=145.0,
            ema_50=138.0,
            rsi_14=58.0,
            macd=0.5,
            macd_signal=1.2,
            macd_histogram=-0.7,
            atr_14=3.0,
            volume=120000,
            volume_sma_20=100000.0,
            volume_ratio=1.2,
        )
        # Default config includes MACD -> bearish MACD prevents BUY -> HOLD
        sig_default, _, _, _, ev_default, _, _, _ = evaluate_rules(indicators, dq)
        self.assertEqual(sig_default, TechnicalSignalEnum.HOLD)

        # Custom config disables MACD -> remaining active signals are bullish -> BUY_CANDIDATE
        cfg_no_macd = SignalConfig(use_macd=False)
        sig_custom, _, sat, unsat, ev_custom, _, _, inv_custom = evaluate_rules(
            indicators, dq, config=cfg_no_macd
        )
        self.assertEqual(sig_custom, TechnicalSignalEnum.BUY_CANDIDATE)
        self.assertNotIn("MACD_BULLISH_CROSS", sat)
        self.assertNotIn("MACD_BEARISH_CROSS", sat)
        self.assertNotIn("MACD_BEARISH_CROSS", unsat)
        self.assertFalse(any("MACD" in line for line in ev_custom))
        self.assertFalse(any("MACD" in line for line in inv_custom))

    def test_custom_rsi_threshold_alters_buy_to_hold(self):
        dq = DataQuality(total_bars=250, valid_bars=250, has_sufficient_history_for_sma200=True)
        indicators = IndicatorValues(
            current_price=150.0,
            sma_20=146.0,
            sma_50=140.0,
            sma_200=120.0,
            ema_20=145.0,
            ema_50=138.0,
            rsi_14=65.0,
            macd=2.5,
            macd_signal=1.2,
            macd_histogram=1.3,
            atr_14=3.0,
            volume=120000,
            volume_sma_20=100000.0,
            volume_ratio=1.2,
        )
        # Default RSI cap 70 -> BUY_CANDIDATE
        sig_default, _, _, _, _, _, _, _ = evaluate_rules(indicators, dq)
        self.assertEqual(sig_default, TechnicalSignalEnum.BUY_CANDIDATE)

        # Tighter overbought threshold 60 -> RSI 65 is overbought -> HOLD & summary cites (> 60)
        cfg_strict_rsi = SignalConfig(rsi_overbought=60.0)
        sig_custom, _, sat, _, ev, _, _, _ = evaluate_rules(indicators, dq, config=cfg_strict_rsi)
        self.assertEqual(sig_custom, TechnicalSignalEnum.HOLD)
        self.assertIn("RSI_OVERBOUGHT", sat)
        self.assertTrue(any("> 60" in line for line in ev))

    def test_volume_and_atr_gates_alter_recommendation(self):
        dq = DataQuality(total_bars=250, valid_bars=250, has_sufficient_history_for_sma200=True)
        indicators = IndicatorValues(
            current_price=100.0,
            sma_20=98.0,
            sma_50=95.0,
            sma_200=90.0,
            ema_20=97.0,
            ema_50=94.0,
            rsi_14=55.0,
            macd=1.5,
            macd_signal=0.8,
            macd_histogram=0.7,
            atr_14=6.0,  # 6% > 4%
            volume=70000,
            volume_sma_20=100000.0,
            volume_ratio=0.7,
        )
        # Require volume >= 1.0x -> blocks BUY -> HOLD
        cfg_vol = SignalConfig(volume_require_confirmation=True)
        sig_vol, _, _, _, _, ca_vol, _, _ = evaluate_rules(indicators, dq, config=cfg_vol)
        self.assertEqual(sig_vol, TechnicalSignalEnum.HOLD)
        self.assertTrue(any("Volume ratio" in c for c in ca_vol))

        # Avoid high volatility (> 4%) -> AVOID
        cfg_atr = SignalConfig(atr_max_volatility_ratio=0.04, atr_avoid_high_volatility=True)
        sig_atr, _, _, _, ev_atr, _, _, _ = evaluate_rules(indicators, dq, config=cfg_atr)
        self.assertEqual(sig_atr, TechnicalSignalEnum.AVOID)
        self.assertTrue(any("ATR/Price" in e for e in ev_atr))

    def test_all_signals_disabled_returns_unavailable(self):
        dq = DataQuality(total_bars=60, valid_bars=60, has_sufficient_history_for_sma200=False)
        indicators = IndicatorValues(current_price=100.0)
        cfg_none = SignalConfig(
            use_ema_short=False,
            use_sma_medium=False,
            use_sma_long=False,
            use_rsi=False,
            use_macd=False,
            use_volume=False,
            use_atr=False,
        )
        sig, sig_type, _, unsat, _, _, _, _ = evaluate_rules(indicators, dq, config=cfg_none)
        self.assertEqual(sig, TechnicalSignalEnum.UNAVAILABLE)
        self.assertEqual(sig_type, SignalTypeEnum.DATA_INSUFFICIENT)
        self.assertIn("AT_LEAST_ONE_SIGNAL_ENABLED", unsat)

    @patch("StockPrism.signals.engine.fetch_historical_ohlcv")
    def test_post_analyze_endpoint_with_custom_config(self, mock_fetch):
        dates = pd.date_range("2025-01-01", periods=120)
        c = [100.0 + i * 0.4 for i in range(120)]
        mock_df = pd.DataFrame(
            {
                "Close": c,
                "High": [p + 1.5 for p in c],
                "Low": [p - 1.5 for p in c],
                "Open": [p - 0.2 for p in c],
                "Volume": [100000] * 120,
            },
            index=dates,
        )
        mock_fetch.return_value = (mock_df, "Custom Config Corp")
        client = TestClient(app)

        payload = {
            "symbol": "CUSTOM",
            "config": {
                "use_ema_short": True,
                "use_sma_medium": True,
                "use_sma_long": False,
                "use_rsi": True,
                "use_macd": False,
                "use_volume": True,
                "use_atr": False,
                "ema_short_period": 9,
                "sma_medium_period": 25,
                "rsi_period": 10,
                "rsi_oversold": 25.0,
                "rsi_constructive_min": 40.0,
                "rsi_overbought": 80.0,
            },
        }
        res = client.post("/api/signals/analyze", json=payload)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["ticker"], "CUSTOM")
        self.assertIsNone(data["indicators"]["macd"])
        self.assertIsNone(data["indicators"]["atr_14"])
        self.assertIsNone(data["indicators"]["sma_200"])
        self.assertIsNotNone(data["indicators"]["ema_20"])
        self.assertIn("EMA (9)", data["active_signals"])
        self.assertIn("SMA (25)", data["active_signals"])
        self.assertIn("RSI (10)", data["active_signals"])
        self.assertIn("PRICE_ABOVE_EMA9", data["satisfied_rules"])
        self.assertIn("PRICE_ABOVE_SMA25", data["satisfied_rules"])

        # Invalid MACD config (fast >= slow) should return 422
        bad_res = client.post(
            "/api/signals/analyze",
            json={"symbol": "CUSTOM", "config": {"macd_fast": 30, "macd_slow": 12}},
        )
        self.assertEqual(bad_res.status_code, 422)
