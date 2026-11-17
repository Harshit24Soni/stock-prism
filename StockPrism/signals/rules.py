from typing import List, Tuple
from StockPrism.signals.models import (
    TechnicalSignalEnum,
    SignalTypeEnum,
    IndicatorValues,
    DataQuality,
)


def evaluate_rules(
    indicators: IndicatorValues,
    data_quality: DataQuality,
    prev_macd_hist: float | None = None,
) -> Tuple[
    TechnicalSignalEnum,
    SignalTypeEnum,
    List[str],
    List[str],
    List[str],
    List[str],
    List[str],
    List[str],
]:
    """
    Deterministically evaluates technical indicators against strict, transparent rules.
    Returns:
    (signal, signal_type, satisfied_rules, unsatisfied_rules, supporting_evidence, counterarguments, risks, invalidation_conditions)
    """
    satisfied: List[str] = []
    unsatisfied: List[str] = []
    evidence: List[str] = []
    counterarguments: List[str] = []
    risks: List[str] = []
    invalidation: List[str] = []

    # -------------------------------------------------------------------------
    # 1. Check Data Sufficiency First
    # -------------------------------------------------------------------------
    if data_quality.valid_bars < 20 or indicators.current_price <= 0:
        signal = TechnicalSignalEnum.UNAVAILABLE
        signal_type = SignalTypeEnum.DATA_INSUFFICIENT
        reason = (
            f"Insufficient valid historical data ({data_quality.valid_bars} valid bars). "
            "Minimum 20 bars required for basic indicator evaluation."
        )
        unsatisfied.append("DATA_SUFFICIENCY_20_BARS")
        evidence.append("Signal computation suspended due to lack of trading history.")
        risks.append("Evaluation cannot be performed reliably without sufficient historical sample.")
        invalidation.append("Acquire at least 20 consecutive trading days of OHLCV data.")
        return signal, signal_type, satisfied, unsatisfied, evidence, counterarguments, risks, invalidation

    satisfied.append("DATA_SUFFICIENCY_20_BARS")
    p = indicators.current_price

    # -------------------------------------------------------------------------
    # 2. Rule Checklist Evaluation
    # -------------------------------------------------------------------------
    # Price vs Moving Averages
    if indicators.ema_20 is not None:
        if p > indicators.ema_20:
            satisfied.append("PRICE_ABOVE_EMA20")
        else:
            unsatisfied.append("PRICE_ABOVE_EMA20")

    if indicators.sma_50 is not None:
        if p > indicators.sma_50:
            satisfied.append("PRICE_ABOVE_SMA50")
        else:
            unsatisfied.append("PRICE_ABOVE_SMA50")

    if indicators.sma_200 is not None:
        if p > indicators.sma_200:
            satisfied.append("PRICE_ABOVE_SMA200")
        else:
            unsatisfied.append("PRICE_ABOVE_SMA200")

        if indicators.sma_50 is not None:
            if indicators.sma_50 > indicators.sma_200:
                satisfied.append("GOLDEN_CROSS_ALIGNMENT")
            else:
                satisfied.append("DEATH_CROSS_ALIGNMENT")

    # Momentum - RSI
    if indicators.rsi_14 is not None:
        rsi = indicators.rsi_14
        if 40.0 <= rsi <= 70.0:
            satisfied.append("RSI_CONSTRUCTIVE_RANGE")
        elif rsi > 70.0:
            satisfied.append("RSI_OVERBOUGHT")
        elif rsi < 30.0:
            satisfied.append("RSI_OVERSOLD")
        else:
            satisfied.append("RSI_BEARISH_MOMENTUM")

    # Momentum - MACD
    if indicators.macd is not None and indicators.macd_signal is not None:
        if indicators.macd > indicators.macd_signal:
            satisfied.append("MACD_BULLISH_CROSS")
        else:
            satisfied.append("MACD_BEARISH_CROSS")

        if indicators.macd_histogram is not None and prev_macd_hist is not None:
            if indicators.macd_histogram > prev_macd_hist and indicators.macd_histogram > 0:
                satisfied.append("MACD_MOMENTUM_EXPANDING")

    # Volume & Volatility
    if indicators.volume_ratio is not None:
        if indicators.volume_ratio >= 1.0:
            satisfied.append("VOLUME_ABOVE_AVERAGE")
        else:
            unsatisfied.append("VOLUME_ABOVE_AVERAGE")

    if indicators.atr_14 is not None and p > 0:
        volatility_ratio = indicators.atr_14 / p
        if volatility_ratio <= 0.05:
            satisfied.append("VOLATILITY_NORMAL")
        else:
            unsatisfied.append("VOLATILITY_NORMAL")
            risks.append(f"Elevated daily volatility (ATR/Price: {volatility_ratio:.1%}).")

    # -------------------------------------------------------------------------
    # 3. Deterministic Signal Determination
    # -------------------------------------------------------------------------
    has_ema20 = "PRICE_ABOVE_EMA20" in satisfied
    has_sma50 = "PRICE_ABOVE_SMA50" in satisfied
    has_sma200 = "PRICE_ABOVE_SMA200" in satisfied
    has_macd_bullish = "MACD_BULLISH_CROSS" in satisfied
    has_macd_bearish = "MACD_BEARISH_CROSS" in satisfied
    has_rsi_constructive = "RSI_CONSTRUCTIVE_RANGE" in satisfied
    is_rsi_overbought = "RSI_OVERBOUGHT" in satisfied
    is_rsi_oversold = "RSI_OVERSOLD" in satisfied
    is_death_cross = "DEATH_CROSS_ALIGNMENT" in satisfied

    # Check for AVOID (Entrenched macro downtrend / structural weakness / Death Cross)
    # A true entrenched downtrend occurs when the 50-day SMA is below the 200-day SMA (Death Cross)
    # and price is below long-term moving averages.
    if is_death_cross and not has_sma200:
        signal = TechnicalSignalEnum.AVOID
        signal_type = SignalTypeEnum.NEUTRAL_OBSERVATION

        evidence.append("Asset is trading in an entrenched downtrend below major intermediate and long-term moving averages.")
        evidence.append("50-day SMA is below 200-day SMA (Death Cross alignment), confirming macro structural weakness.")
        if indicators.sma_200 is not None:
            evidence.append(f"Price ({p:.2f}) trades well below long-term 200-day SMA ({indicators.sma_200:.2f}).")
        evidence.append("Negative momentum dominant across multiple time horizons.")

        if is_rsi_oversold:
            counterarguments.append("RSI is deeply oversold; potential for erratic counter-trend bounces exists.")

        risks.append("Attempting to catch a falling knife in a prolonged downtrend carries severe capital destruction risk.")
        risks.append("Lack of institutional accumulation on up-days; distribution pressure remains elevated.")

        if indicators.sma_50 is not None:
            invalidation.append(f"Breakout and base formation above 50 SMA ({indicators.sma_50:.2f}) required to reassess setup.")

    # Check for BUY CANDIDATE (Entry Candidate)
    # Constructive alignment: Above EMA20 and SMA50, MACD positive, RSI healthy (not overbought)
    # If SMA200 is available, must also be above SMA200
    elif has_ema20 and has_sma50 and has_macd_bullish and has_rsi_constructive and (has_sma200 if indicators.sma_200 is not None else True):
        signal = TechnicalSignalEnum.BUY_CANDIDATE
        signal_type = SignalTypeEnum.ENTRY_CANDIDATE

        evidence.append(f"Price ({p:.2f}) trades above both short-term 20 EMA and intermediate 50 SMA.")
        if indicators.sma_200 is not None:
            evidence.append(f"Price is positioned above long-term 200 SMA ({indicators.sma_200:.2f}).")
        evidence.append("MACD line remains positive above the signal line, confirming upward momentum.")
        evidence.append(f"RSI 14 ({indicators.rsi_14:.1f}) is in the constructive 40-70 zone without overextension.")

        if "VOLUME_ABOVE_AVERAGE" not in satisfied and indicators.volume_ratio is not None:
            counterarguments.append(f"Volume ratio ({indicators.volume_ratio:.2f}x) is below 20-day average; watch for volume confirmation on breakouts.")

        risks.append("Broad market pullbacks can drag high-momentum candidates lower.")
        risks.append("Unexpected corporate actions, earnings announcements, or macroeconomic data releases.")

        if indicators.ema_20 is not None:
            invalidation.append(f"Daily close below 20 EMA ({indicators.ema_20:.2f}) indicates short-term momentum failure.")
        if indicators.sma_50 is not None:
            invalidation.append(f"Daily close below 50 SMA ({indicators.sma_50:.2f}) violates intermediate support structure.")
        invalidation.append("MACD crossing below signal line invalidates bullish momentum setup.")

    # Check for SELL CANDIDATE (Exit Signal)
    # Loss of intermediate support: Below EMA20 and SMA50 with bearish MACD,
    # OR sharp overbought rejection.
    elif (not has_ema20 and not has_sma50 and has_macd_bearish) or (is_rsi_overbought and not has_ema20):
        signal = TechnicalSignalEnum.SELL_CANDIDATE
        signal_type = SignalTypeEnum.EXIT_SIGNAL

        evidence.append(f"Price ({p:.2f}) has broken below both 20 EMA and 50 SMA support lines.")
        evidence.append("MACD line is below the signal line in negative/distribution momentum.")
        if indicators.rsi_14 is not None:
            evidence.append(f"RSI 14 ({indicators.rsi_14:.1f}) confirms weakening strength or overbought reversal.")

        if is_rsi_oversold:
            counterarguments.append("RSI is approaching oversold territory (< 30), which may trigger a short-term relief bounce.")

        risks.append("Oversold short squeeze or sudden reversal on positive corporate headlines.")
        risks.append("Whipsaw price action near key round psychological numbers.")

        if indicators.ema_20 is not None:
            invalidation.append(f"Reclaiming and holding above 20 EMA ({indicators.ema_20:.2f}) invalidates immediate exit bias.")
        invalidation.append("Bullish MACD crossover on expanding volume signals stabilization.")

    # Check for HOLD (Existing position maintenance)
    # Trend is favorable (above 50 SMA or 200 SMA), but not a fresh entry candidate
    # (e.g., RSI > 70 overbought, or consolidating mildly)
    elif (has_sma50 or (has_sma200 and has_ema20)):
        signal = TechnicalSignalEnum.HOLD
        signal_type = SignalTypeEnum.NEUTRAL_OBSERVATION

        evidence.append(f"Intermediate structure remains intact above key moving averages.")
        if is_rsi_overbought:
            evidence.append(f"RSI 14 ({indicators.rsi_14:.1f}) is in overbought territory (> 70); profitable positions may be trailed rather than opening new risk.")
            counterarguments.append("Overbought conditions suggest higher probability of a consolidation pause or minor pullback.")
        else:
            evidence.append("Price is consolidating within intermediate trend bounds.")

        risks.append("Extended sideways consolidation may erode momentum.")
        risks.append("Trailing stops should be respected to protect accumulated unrealized gains.")

        if indicators.sma_50 is not None:
            invalidation.append(f"Sustained break below 50 SMA ({indicators.sma_50:.2f}) shifts signal from HOLD to SELL CANDIDATE.")

    # Neutral / Mixed Fallback
    else:
        signal = TechnicalSignalEnum.HOLD
        signal_type = SignalTypeEnum.NEUTRAL_OBSERVATION
        evidence.append("Indicators show mixed or conflicting trend and momentum signals.")
        counterarguments.append("Neither clear bullish entry setup nor confirmed breakdown exit criteria are met.")
        risks.append("Chop and range-bound volatility may produce false signals.")
        invalidation.append("Wait for clear expansion above 20 EMA or breakdown below 50 SMA.")

    return (
        signal,
        signal_type,
        satisfied,
        unsatisfied,
        evidence,
        counterarguments,
        risks,
        invalidation,
    )
