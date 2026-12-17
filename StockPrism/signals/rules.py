from typing import List, Optional, Tuple
from StockPrism.signals.models import (
    TechnicalSignalEnum,
    SignalTypeEnum,
    IndicatorValues,
    DataQuality,
    SignalConfig,
)


def _min_required_bars(cfg: SignalConfig) -> int:
    if cfg == SignalConfig():
        return 20
    periods: List[int] = []
    if cfg.use_ema_short:
        periods.append(cfg.ema_short_period)
    if cfg.use_sma_medium:
        periods.append(cfg.sma_medium_period)
    if cfg.use_sma_long:
        periods.append(cfg.sma_long_period)
    if cfg.use_rsi:
        periods.append(cfg.rsi_period + 1)
    if cfg.use_macd:
        periods.append(cfg.macd_slow)
    if cfg.use_volume:
        periods.append(cfg.volume_period)
    if cfg.use_atr:
        periods.append(cfg.atr_period)
    if not periods:
        return 1
    return max(5, min(20, min(periods)))


def evaluate_rules(
    indicators: IndicatorValues,
    data_quality: DataQuality,
    prev_macd_hist: float | None = None,
    config: Optional[SignalConfig] = None,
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
    Deterministically evaluates configured technical indicators against strict, transparent rules.
    Only enabled signals in `config` contribute to the rule checklist, summary, and recommendation.
    Returns:
    (signal, signal_type, satisfied_rules, unsatisfied_rules, supporting_evidence, counterarguments, risks, invalidation_conditions)
    """
    cfg = config or SignalConfig()
    satisfied: List[str] = []
    unsatisfied: List[str] = []
    evidence: List[str] = []
    counterarguments: List[str] = []
    risks: List[str] = []
    invalidation: List[str] = []

    any_signal_enabled = any([
        cfg.use_ema_short,
        cfg.use_sma_medium,
        cfg.use_sma_long,
        cfg.use_rsi,
        cfg.use_macd,
        cfg.use_volume,
        cfg.use_atr,
    ])
    if not any_signal_enabled:
        unsatisfied.append("AT_LEAST_ONE_SIGNAL_ENABLED")
        evidence.append("No technical signals are currently selected in your active configuration.")
        risks.append("Trend, momentum, volume, and volatility evaluations are all disabled.")
        invalidation.append("Enable one or more technical signals or select a saved signal group to evaluate this stock.")
        return (
            TechnicalSignalEnum.UNAVAILABLE,
            SignalTypeEnum.DATA_INSUFFICIENT,
            satisfied,
            unsatisfied,
            evidence,
            counterarguments,
            risks,
            invalidation,
        )

    # -------------------------------------------------------------------------
    # 1. Check Data Sufficiency First
    # -------------------------------------------------------------------------
    min_bars = _min_required_bars(cfg)
    data_rule_name = "DATA_SUFFICIENCY_20_BARS" if min_bars == 20 else f"DATA_SUFFICIENCY_{min_bars}_BARS"

    if data_quality.valid_bars < min_bars or indicators.current_price <= 0:
        signal = TechnicalSignalEnum.UNAVAILABLE
        signal_type = SignalTypeEnum.DATA_INSUFFICIENT
        unsatisfied.append(data_rule_name)
        evidence.append("Signal computation suspended due to lack of trading history.")
        risks.append("Evaluation cannot be performed reliably without sufficient historical sample.")
        invalidation.append(f"Acquire at least {min_bars} consecutive trading days of OHLCV data.")
        return signal, signal_type, satisfied, unsatisfied, evidence, counterarguments, risks, invalidation

    satisfied.append(data_rule_name)
    p = indicators.current_price

    # -------------------------------------------------------------------------
    # 2. Rule Checklist Evaluation (strictly over enabled & computed signals)
    # -------------------------------------------------------------------------
    ema_label = f"{cfg.ema_short_period} EMA"
    sma_med_label = f"{cfg.sma_medium_period} SMA"
    sma_long_label = f"{cfg.sma_long_period} SMA"

    ema_rule = "PRICE_ABOVE_EMA20" if cfg.ema_short_period == 20 else f"PRICE_ABOVE_EMA{cfg.ema_short_period}"
    sma_med_rule = "PRICE_ABOVE_SMA50" if cfg.sma_medium_period == 50 else f"PRICE_ABOVE_SMA{cfg.sma_medium_period}"
    sma_long_rule = "PRICE_ABOVE_SMA200" if cfg.sma_long_period == 200 else f"PRICE_ABOVE_SMA{cfg.sma_long_period}"

    ema_active = cfg.use_ema_short and indicators.ema_20 is not None
    sma_med_active = cfg.use_sma_medium and indicators.sma_50 is not None
    sma_long_active = cfg.use_sma_long and indicators.sma_200 is not None
    rsi_active = cfg.use_rsi and indicators.rsi_14 is not None
    macd_active = cfg.use_macd and indicators.macd is not None and indicators.macd_signal is not None
    vol_active = cfg.use_volume and indicators.volume_ratio is not None
    atr_active = cfg.use_atr and indicators.atr_14 is not None and p > 0

    has_ema_short = False
    below_ema_short = False
    if ema_active and indicators.ema_20 is not None:
        if p > indicators.ema_20:
            satisfied.append(ema_rule)
            has_ema_short = True
        else:
            unsatisfied.append(ema_rule)
            below_ema_short = True

    has_sma_medium = False
    below_sma_medium = False
    if sma_med_active and indicators.sma_50 is not None:
        if p > indicators.sma_50:
            satisfied.append(sma_med_rule)
            has_sma_medium = True
        else:
            unsatisfied.append(sma_med_rule)
            below_sma_medium = True

    has_sma_long = False
    below_sma_long = False
    is_golden_cross = False
    is_death_cross = False
    if sma_long_active and indicators.sma_200 is not None:
        if p > indicators.sma_200:
            satisfied.append(sma_long_rule)
            has_sma_long = True
        else:
            unsatisfied.append(sma_long_rule)
            below_sma_long = True

        if sma_med_active and indicators.sma_50 is not None:
            if indicators.sma_50 > indicators.sma_200:
                satisfied.append("GOLDEN_CROSS_ALIGNMENT")
                is_golden_cross = True
            else:
                satisfied.append("DEATH_CROSS_ALIGNMENT")
                is_death_cross = True

    # Momentum - RSI
    has_rsi_constructive = False
    is_rsi_overbought = False
    is_rsi_oversold = False
    is_rsi_bearish = False
    if rsi_active and indicators.rsi_14 is not None:
        rsi = indicators.rsi_14
        if cfg.rsi_constructive_min <= rsi <= cfg.rsi_overbought:
            satisfied.append("RSI_CONSTRUCTIVE_RANGE")
            has_rsi_constructive = True
        elif rsi > cfg.rsi_overbought:
            satisfied.append("RSI_OVERBOUGHT")
            is_rsi_overbought = True
        elif rsi < cfg.rsi_oversold:
            satisfied.append("RSI_OVERSOLD")
            is_rsi_oversold = True
        else:
            satisfied.append("RSI_BEARISH_MOMENTUM")
            is_rsi_bearish = True

    # Momentum - MACD
    has_macd_bullish = False
    has_macd_bearish = False
    if macd_active and indicators.macd is not None and indicators.macd_signal is not None:
        if indicators.macd > indicators.macd_signal:
            satisfied.append("MACD_BULLISH_CROSS")
            has_macd_bullish = True
        else:
            satisfied.append("MACD_BEARISH_CROSS")
            has_macd_bearish = True

        if indicators.macd_histogram is not None and prev_macd_hist is not None:
            if indicators.macd_histogram > prev_macd_hist and indicators.macd_histogram > 0:
                satisfied.append("MACD_MOMENTUM_EXPANDING")

    # Volume
    has_volume_above_avg = False
    if vol_active and indicators.volume_ratio is not None:
        if indicators.volume_ratio >= cfg.volume_min_ratio:
            satisfied.append("VOLUME_ABOVE_AVERAGE")
            has_volume_above_avg = True
        else:
            unsatisfied.append("VOLUME_ABOVE_AVERAGE")

    # Volatility (ATR)
    has_normal_volatility = True
    is_volatility_elevated = False
    volatility_ratio = 0.0
    if atr_active and indicators.atr_14 is not None:
        volatility_ratio = indicators.atr_14 / p
        if volatility_ratio <= cfg.atr_max_volatility_ratio:
            satisfied.append("VOLATILITY_NORMAL")
            has_normal_volatility = True
        else:
            unsatisfied.append("VOLATILITY_NORMAL")
            has_normal_volatility = False
            is_volatility_elevated = True
            risks.append(
                f"Elevated daily volatility ({cfg.atr_period}-day ATR/Price: {volatility_ratio:.1%} > {cfg.atr_max_volatility_ratio:.1%} limit)."
            )

    # -------------------------------------------------------------------------
    # 3. Deterministic Signal Determination Across Enabled Signals
    # -------------------------------------------------------------------------
    directional_active_count = sum([
        1 if ema_active else 0,
        1 if sma_med_active else 0,
        1 if sma_long_active else 0,
        1 if rsi_active else 0,
        1 if macd_active else 0,
    ])

    bullish_checks: List[bool] = []
    if ema_active:
        bullish_checks.append(has_ema_short)
    if sma_med_active:
        bullish_checks.append(has_sma_medium)
    if sma_long_active:
        bullish_checks.append(has_sma_long)
    if macd_active:
        bullish_checks.append(has_macd_bullish)
    if rsi_active:
        bullish_checks.append(has_rsi_constructive)
    if vol_active and cfg.volume_require_confirmation:
        bullish_checks.append(has_volume_above_avg)

    all_bullish_met = directional_active_count > 0 and all(bullish_checks)

    ma_bearish = False
    if ema_active or sma_med_active:
        ma_bearish = (not ema_active or below_ema_short) and (not sma_med_active or below_sma_medium)
    elif sma_long_active:
        ma_bearish = below_sma_long
    else:
        ma_bearish = True  # No MAs active; evaluate momentum directly

    if macd_active and rsi_active:
        momentum_bearish = has_macd_bearish if (ema_active or sma_med_active or sma_long_active) else (
            has_macd_bearish and (is_rsi_bearish or is_rsi_oversold or is_rsi_overbought)
        )
    elif macd_active:
        momentum_bearish = has_macd_bearish
    elif rsi_active:
        momentum_bearish = is_rsi_bearish or is_rsi_overbought
    else:
        momentum_bearish = ema_active or sma_med_active or sma_long_active

    overbought_rejection = rsi_active and is_rsi_overbought and (
        (ema_active and below_ema_short)
        or (not ema_active and macd_active and has_macd_bearish)
        or (not ema_active and not macd_active and sma_med_active and below_sma_medium)
        or (not ema_active and not macd_active and not sma_med_active)
    )

    # Check for AVOID
    if is_death_cross and below_sma_long:
        signal = TechnicalSignalEnum.AVOID
        signal_type = SignalTypeEnum.NEUTRAL_OBSERVATION

        evidence.append(
            f"Asset is trading in an entrenched downtrend below major {sma_med_label} and {sma_long_label} averages."
        )
        evidence.append(
            f"{sma_med_label} is below {sma_long_label} (Death Cross alignment), confirming macro structural weakness."
        )
        if indicators.sma_200 is not None:
            evidence.append(f"Price ({p:.2f}) trades below long-term {sma_long_label} ({indicators.sma_200:.2f}).")
        if macd_active and has_macd_bearish:
            evidence.append(f"MACD ({cfg.macd_fast},{cfg.macd_slow},{cfg.macd_signal}) confirms negative momentum.")

        if is_rsi_oversold:
            counterarguments.append(
                f"RSI {cfg.rsi_period} ({indicators.rsi_14:.1f}) is deeply oversold (< {cfg.rsi_oversold:g}); potential for erratic counter-trend bounces exists."
            )

        risks.append("Attempting to catch a falling knife in a prolonged downtrend carries severe capital destruction risk.")
        risks.append("Lack of institutional accumulation on up-days; distribution pressure remains elevated.")

        if sma_med_active and indicators.sma_50 is not None:
            invalidation.append(
                f"Breakout and base formation above {sma_med_label} ({indicators.sma_50:.2f}) required to reassess setup."
            )

    elif cfg.atr_avoid_high_volatility and atr_active and is_volatility_elevated:
        signal = TechnicalSignalEnum.AVOID
        signal_type = SignalTypeEnum.NEUTRAL_OBSERVATION

        evidence.append(
            f"Active volatility guard triggered: {cfg.atr_period}-day ATR/Price ({volatility_ratio:.1%}) exceeds the configured {cfg.atr_max_volatility_ratio:.1%} threshold."
        )
        if directional_active_count > 0 and all_bullish_met:
            counterarguments.append("Directional trend/momentum indicators lean constructive, but excess volatility blocks entry under your active configuration.")
        risks.append("Elevated price swings increase stop-loss slippage and downside gap risk.")
        invalidation.append(
            f"Daily volatility compressing to or below {cfg.atr_max_volatility_ratio:.1%} ATR/Price removes the volatility AVOID block."
        )

    # Check for BUY CANDIDATE
    elif all_bullish_met and (not cfg.atr_avoid_high_volatility or has_normal_volatility):
        signal = TechnicalSignalEnum.BUY_CANDIDATE
        signal_type = SignalTypeEnum.ENTRY_CANDIDATE

        if ema_active and sma_med_active:
            evidence.append(f"Price ({p:.2f}) trades above both short-term {ema_label} and intermediate {sma_med_label}.")
        elif ema_active and indicators.ema_20 is not None:
            evidence.append(f"Price ({p:.2f}) trades above short-term {ema_label} ({indicators.ema_20:.2f}).")
        elif sma_med_active and indicators.sma_50 is not None:
            evidence.append(f"Price ({p:.2f}) trades above intermediate {sma_med_label} ({indicators.sma_50:.2f}).")

        if sma_long_active and indicators.sma_200 is not None:
            evidence.append(f"Price is positioned above long-term {sma_long_label} ({indicators.sma_200:.2f}).")

        if macd_active:
            evidence.append("MACD line remains positive above the signal line, confirming upward momentum.")

        if rsi_active and indicators.rsi_14 is not None:
            evidence.append(
                f"RSI {cfg.rsi_period} ({indicators.rsi_14:.1f}) is in the constructive {cfg.rsi_constructive_min:g}-{cfg.rsi_overbought:g} zone without overextension."
            )

        if vol_active and indicators.volume_ratio is not None:
            if has_volume_above_avg and cfg.volume_require_confirmation:
                evidence.append(
                    f"Volume ratio ({indicators.volume_ratio:.2f}x) confirms participation at or above the {cfg.volume_min_ratio:g}x threshold."
                )
            elif not has_volume_above_avg:
                counterarguments.append(
                    f"Volume ratio ({indicators.volume_ratio:.2f}x) is below {cfg.volume_period}-day threshold ({cfg.volume_min_ratio:g}x); watch for volume confirmation on breakouts."
                )

        risks.append("Broad market pullbacks can drag high-momentum candidates lower.")
        risks.append("Unexpected corporate actions, earnings announcements, or macroeconomic data releases.")

        if ema_active and indicators.ema_20 is not None:
            invalidation.append(f"Daily close below {ema_label} ({indicators.ema_20:.2f}) indicates short-term momentum failure.")
        if sma_med_active and indicators.sma_50 is not None:
            invalidation.append(f"Daily close below {sma_med_label} ({indicators.sma_50:.2f}) violates intermediate support structure.")
        if sma_long_active and not sma_med_active and indicators.sma_200 is not None:
            invalidation.append(f"Daily close below {sma_long_label} ({indicators.sma_200:.2f}) invalidates long-term trend posture.")
        if macd_active:
            invalidation.append("MACD crossing below signal line invalidates bullish momentum setup.")
        if rsi_active and not ema_active and not macd_active:
            invalidation.append(f"RSI {cfg.rsi_period} dropping below {cfg.rsi_constructive_min:g} weakens momentum posture.")

    # Check for SELL CANDIDATE
    elif (directional_active_count > 0 and ma_bearish and momentum_bearish) or overbought_rejection:
        signal = TechnicalSignalEnum.SELL_CANDIDATE
        signal_type = SignalTypeEnum.EXIT_SIGNAL

        if ema_active and sma_med_active and below_ema_short and below_sma_medium:
            evidence.append(f"Price ({p:.2f}) has broken below both {ema_label} and {sma_med_label} support lines.")
        elif ema_active and below_ema_short and indicators.ema_20 is not None:
            evidence.append(f"Price ({p:.2f}) has broken below {ema_label} ({indicators.ema_20:.2f}) support.")
        elif sma_med_active and below_sma_medium and indicators.sma_50 is not None:
            evidence.append(f"Price ({p:.2f}) has broken below {sma_med_label} ({indicators.sma_50:.2f}) support.")
        elif sma_long_active and below_sma_long and indicators.sma_200 is not None:
            evidence.append(f"Price ({p:.2f}) is trading below {sma_long_label} ({indicators.sma_200:.2f}).")

        if macd_active and has_macd_bearish:
            evidence.append("MACD line is below the signal line in negative/distribution momentum.")
        if rsi_active and indicators.rsi_14 is not None:
            evidence.append(
                f"RSI {cfg.rsi_period} ({indicators.rsi_14:.1f}) confirms weakening strength or overbought reversal."
            )

        if is_rsi_oversold:
            counterarguments.append(
                f"RSI is approaching oversold territory (< {cfg.rsi_oversold:g}), which may trigger a short-term relief bounce."
            )

        risks.append("Oversold short squeeze or sudden reversal on positive corporate headlines.")
        risks.append("Whipsaw price action near key round psychological numbers.")

        if ema_active and indicators.ema_20 is not None:
            invalidation.append(f"Reclaiming and holding above {ema_label} ({indicators.ema_20:.2f}) invalidates immediate exit bias.")
        elif sma_med_active and indicators.sma_50 is not None:
            invalidation.append(f"Reclaiming and holding above {sma_med_label} ({indicators.sma_50:.2f}) invalidates immediate exit bias.")
        if macd_active:
            invalidation.append("Bullish MACD crossover on expanding volume signals stabilization.")

    # Check for HOLD (Constructive trend intact or Volume/ATR-only observation)
    elif has_sma_medium or (has_sma_long and has_ema_short) or (not sma_med_active and not sma_long_active and has_ema_short):
        signal = TechnicalSignalEnum.HOLD
        signal_type = SignalTypeEnum.NEUTRAL_OBSERVATION

        evidence.append("Intermediate structure remains intact above active moving averages.")
        if is_rsi_overbought and indicators.rsi_14 is not None:
            evidence.append(
                f"RSI {cfg.rsi_period} ({indicators.rsi_14:.1f}) is in overbought territory (> {cfg.rsi_overbought:g}); profitable positions may be trailed rather than opening new risk."
            )
            counterarguments.append("Overbought conditions suggest higher probability of a consolidation pause or minor pullback.")
        else:
            evidence.append("Price is consolidating within active trend bounds without full entry alignment.")

        if vol_active and cfg.volume_require_confirmation and not has_volume_above_avg and indicators.volume_ratio is not None:
            counterarguments.append(
                f"Volume ratio ({indicators.volume_ratio:.2f}x) has not met the required {cfg.volume_min_ratio:g}x breakout threshold."
            )

        risks.append("Extended sideways consolidation may erode momentum.")
        risks.append("Trailing stops should be respected to protect accumulated unrealized gains.")

        if sma_med_active and indicators.sma_50 is not None:
            invalidation.append(f"Sustained break below {sma_med_label} ({indicators.sma_50:.2f}) shifts signal from HOLD to SELL CANDIDATE.")
        elif ema_active and indicators.ema_20 is not None:
            invalidation.append(f"Sustained break below {ema_label} ({indicators.ema_20:.2f}) shifts signal from HOLD to SELL CANDIDATE.")

    # Neutral / Mixed / Non-directional Fallback
    else:
        signal = TechnicalSignalEnum.HOLD
        signal_type = SignalTypeEnum.NEUTRAL_OBSERVATION

        if directional_active_count == 0:
            evidence.append("Only non-directional filter signals (Volume / Volatility) are currently enabled.")
            if vol_active and indicators.volume_ratio is not None:
                evidence.append(
                    f"Volume ratio is {indicators.volume_ratio:.2f}x vs configured {cfg.volume_min_ratio:g}x ({cfg.volume_period}-day avg)."
                )
            if atr_active and indicators.atr_14 is not None:
                evidence.append(
                    f"{cfg.atr_period}-day ATR volatility is {volatility_ratio:.1%} vs configured {cfg.atr_max_volatility_ratio:.1%} cap."
                )
            counterarguments.append("Enable at least one trend or momentum signal (EMA, SMA, RSI, MACD) to generate directional BUY/SELL triggers.")
            risks.append("Volume and volatility alone cannot confirm price direction.")
            invalidation.append("Add a trend or momentum indicator to convert filter observations into directional signals.")
        else:
            evidence.append("Active indicators show mixed or conflicting trend and momentum signals.")
            counterarguments.append("Neither clear bullish entry setup nor confirmed breakdown exit criteria are met under active signals.")
            risks.append("Chop and range-bound volatility may produce false signals.")
            if ema_active and sma_med_active:
                invalidation.append(f"Wait for clear expansion above {ema_label} or breakdown below {sma_med_label}.")
            elif ema_active:
                invalidation.append(f"Wait for decisive directional movement relative to {ema_label}.")
            elif macd_active or rsi_active:
                invalidation.append("Wait for active momentum indicators (RSI / MACD) to align in the same direction.")
            else:
                invalidation.append("Wait for clear breakout or breakdown across enabled moving averages.")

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
