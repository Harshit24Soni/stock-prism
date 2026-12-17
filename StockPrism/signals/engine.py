import datetime
import pandas as pd
from typing import Optional, Tuple
from StockPrism.utils.tools import _run_with_timeout, DEFAULT_TOOL_TIMEOUT
from StockPrism.utils.logger import get_logger
from StockPrism.signals.models import (
    TechnicalSignalResponse,
    IndicatorValues,
    DataQuality,
    TechnicalSignalEnum,
    SignalTypeEnum,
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

logger = get_logger(__name__)


def get_min_required_bars(config: Optional[SignalConfig] = None) -> int:
    """Determines minimum valid bars required for the active signal configuration."""
    if config is None or config == SignalConfig():
        return 20
    periods = []
    if config.use_ema_short:
        periods.append(config.ema_short_period)
    if config.use_sma_medium:
        periods.append(config.sma_medium_period)
    if config.use_sma_long:
        periods.append(config.sma_long_period)
    if config.use_rsi:
        periods.append(config.rsi_period + 1)
    if config.use_macd:
        periods.append(config.macd_slow)
    if config.use_volume:
        periods.append(config.volume_period)
    if config.use_atr:
        periods.append(config.atr_period)
    if not periods:
        return 1
    return max(5, min(20, min(periods)))


def prepare_ohlcv_dataframe(
    df: pd.DataFrame,
    long_sma_period: Optional[int] = 200,
    min_required_bars: int = 20,
) -> Tuple[pd.DataFrame, DataQuality]:
    """
    Cleans, validates, and quality-checks raw OHLCV market data.
    Ensures chronological ordering, filters out negative/zero prices,
    detects zero-volume days and data staleness.
    """
    warnings = []
    if df is None or df.empty:
        return pd.DataFrame(), DataQuality(
            total_bars=0,
            valid_bars=0,
            has_sufficient_history_for_sma200=False,
            warnings=["No historical market data records were returned."],
        )

    total_bars = len(df)
    clean_df = df.copy()

    # Normalize column names
    col_map = {c: c.capitalize() for c in clean_df.columns}
    clean_df.rename(columns=col_map, inplace=True)

    required_cols = ["Close", "High", "Low", "Open", "Volume"]
    for col in required_cols:
        if col not in clean_df.columns:
            warnings.append(f"Required column '{col}' is missing from market dataset.")
            return pd.DataFrame(), DataQuality(
                total_bars=total_bars,
                valid_bars=0,
                has_sufficient_history_for_sma200=False,
                warnings=warnings,
            )

    # Convert numeric
    for col in required_cols:
        clean_df[col] = pd.to_numeric(clean_df[col], errors="coerce")

    # Drop NaNs in essential price columns
    clean_df.dropna(subset=["Close", "High", "Low", "Open"], inplace=True)

    # Filter out invalid non-positive prices
    invalid_prices = clean_df[(clean_df["Close"] <= 0) | (clean_df["High"] <= 0) | (clean_df["Low"] <= 0)]
    if len(invalid_prices) > 0:
        warnings.append(f"Excluded {len(invalid_prices)} bars with non-positive price records.")
        clean_df = clean_df[(clean_df["Close"] > 0) & (clean_df["High"] > 0) & (clean_df["Low"] > 0)]

    # Check for zero volume bars
    zero_vol_count = int((clean_df["Volume"] <= 0).sum())
    if zero_vol_count > 0:
        warnings.append(f"{zero_vol_count} bars contain zero trading volume (e.g., market holidays or non-traded dates).")

    # Ensure chronological order and remove duplicate timestamps
    clean_df.sort_index(inplace=True)
    clean_df = clean_df[~clean_df.index.duplicated(keep="last")]

    valid_bars = len(clean_df)
    target_long_period = long_sma_period if long_sma_period is not None else 200
    has_sma200 = valid_bars >= target_long_period

    if long_sma_period is not None and not has_sma200:
        warnings.append(
            f"Asset history has {valid_bars} valid bars (< {target_long_period} bars needed for {target_long_period} SMA). "
            f"Long-term {target_long_period}-day trend indicator is unavailable."
        )

    if valid_bars < min_required_bars:
        warnings.append(
            f"Asset history has only {valid_bars} valid bars (< {min_required_bars} bars needed). "
            "Insufficient data for reliable technical indicator calculation."
        )

    return clean_df, DataQuality(
        total_bars=total_bars,
        valid_bars=valid_bars,
        has_sufficient_history_for_sma200=has_sma200,
        warnings=warnings,
    )


def compute_all_indicators(
    df: pd.DataFrame,
    data_quality: DataQuality,
    config: Optional[SignalConfig] = None,
) -> Tuple[IndicatorValues, Optional[float]]:
    """
    Computes configured indicators from cleaned OHLCV data.
    Returns (IndicatorValues, previous_macd_histogram).
    """
    if data_quality.valid_bars == 0 or df.empty:
        return IndicatorValues(current_price=0.0), None

    cfg = config or SignalConfig()
    is_default = config is None
    current_price = round(float(df["Close"].iloc[-1]), 2)

    # Helper to extract scalar float cleanly
    def _val(series: pd.Series) -> Optional[float]:
        if series.empty:
            return None
        v = series.iloc[-1]
        return round(float(v), 2) if not pd.isna(v) else None

    # Moving Averages
    sma_20_s = calculate_sma(df["Close"], 20) if (is_default or cfg.use_ema_short) else pd.Series(dtype=float)
    sma_50_s = calculate_sma(df["Close"], cfg.sma_medium_period) if cfg.use_sma_medium else pd.Series(dtype=float)
    sma_200_s = calculate_sma(df["Close"], cfg.sma_long_period) if cfg.use_sma_long else pd.Series(dtype=float)

    ema_20_s = calculate_ema(df["Close"], cfg.ema_short_period) if cfg.use_ema_short else pd.Series(dtype=float)
    ema_50_s = calculate_ema(df["Close"], cfg.sma_medium_period) if (is_default or cfg.use_sma_medium) else pd.Series(dtype=float)

    # RSI
    rsi_s = calculate_rsi(df["Close"], cfg.rsi_period) if cfg.use_rsi else pd.Series(dtype=float)

    # MACD
    prev_macd_hist: Optional[float] = None
    if cfg.use_macd:
        macd_s, signal_s, hist_s = calculate_macd(df["Close"], cfg.macd_fast, cfg.macd_slow, cfg.macd_signal)
        if len(hist_s) >= 2 and not pd.isna(hist_s.iloc[-2]):
            prev_macd_hist = round(float(hist_s.iloc[-2]), 2)
        macd_val = _val(macd_s)
        macd_sig_val = _val(signal_s)
        macd_hist_val = _val(hist_s)
    else:
        macd_val = None
        macd_sig_val = None
        macd_hist_val = None

    # ATR
    atr_s = calculate_atr(df["High"], df["Low"], df["Close"], cfg.atr_period) if cfg.use_atr else pd.Series(dtype=float)

    # Volume
    if cfg.use_volume:
        vol_sma, vol_ratio = calculate_volume_metrics(df["Volume"], cfg.volume_period)
        vol_raw = int(df["Volume"].iloc[-1]) if not pd.isna(df["Volume"].iloc[-1]) else None
    else:
        vol_sma, vol_ratio, vol_raw = None, None, None

    indicators = IndicatorValues(
        current_price=current_price,
        sma_20=_val(sma_20_s),
        sma_50=_val(sma_50_s),
        sma_200=_val(sma_200_s),
        ema_20=_val(ema_20_s),
        ema_50=_val(ema_50_s),
        rsi_14=_val(rsi_s),
        macd=macd_val,
        macd_signal=macd_sig_val,
        macd_histogram=macd_hist_val,
        atr_14=_val(atr_s),
        volume=vol_raw,
        volume_sma_20=vol_sma,
        volume_ratio=vol_ratio,
    )

    return indicators, prev_macd_hist


def fetch_historical_ohlcv(symbol: str, period: str = "1y") -> Tuple[pd.DataFrame, str]:
    """
    Retrieves OHLCV historical data and company name from Yahoo Finance with timeout protection.
    """
    clean_sym = symbol.strip().upper()

    def _fetch():
        import yfinance as yf
        t = yf.Ticker(clean_sym)
        # Period 1y gives ~252 trading bars, enough for 200 SMA
        hist = t.history(period=period, interval="1d")
        name = clean_sym
        try:
            info = t.info
            name = info.get("shortName") or info.get("longName") or clean_sym
        except Exception:
            pass
        return hist, name

    try:
        # Give up to 12s for full 1-year historical dataset retrieval
        hist, name = _run_with_timeout(_fetch, timeout=12.0)
        return hist, name
    except Exception as e:
        logger.error(f"Failed to fetch market data for {clean_sym}: {e}")
        return pd.DataFrame(), clean_sym


def analyze_stock_signals(
    symbol: str,
    df: Optional[pd.DataFrame] = None,
    company_name: Optional[str] = None,
    config: Optional[SignalConfig] = None,
) -> TechnicalSignalResponse:
    """
    High-level entrypoint for deterministic technical signal analysis.
    If df is not provided, fetches live/delayed OHLCV series.
    Calculates indicators and evaluates deterministic strategy rules according to config.
    """
    clean_sym = symbol.strip().upper()
    comp_name = company_name or clean_sym
    cfg = config or SignalConfig()

    if df is None:
        fetch_period = "2y" if (cfg.use_sma_long and cfg.sma_long_period > 220) else "1y"
        raw_df, fetched_name = fetch_historical_ohlcv(clean_sym, period=fetch_period)
        if not company_name:
            comp_name = fetched_name
    else:
        raw_df = df

    # Prepare and sanitize OHLCV data
    clean_df, data_quality = prepare_ohlcv_dataframe(
        raw_df,
        long_sma_period=cfg.sma_long_period if cfg.use_sma_long else None,
        min_required_bars=get_min_required_bars(config),
    )

    # Market data timestamp
    if not clean_df.empty:
        try:
            market_ts = clean_df.index[-1].strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            market_ts = str(clean_df.index[-1])
    else:
        market_ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    # Compute technical indicators
    indicators, prev_macd_hist = compute_all_indicators(clean_df, data_quality, config=cfg)

    # Evaluate deterministic strategy rules
    (
        signal,
        signal_type,
        satisfied,
        unsatisfied,
        evidence,
        counterarguments,
        risks,
        invalidation,
    ) = evaluate_rules(indicators, data_quality, prev_macd_hist, config=cfg)

    return TechnicalSignalResponse(
        ticker=clean_sym,
        company_name=comp_name,
        timeframe="1d",
        signal=signal,
        signal_type=signal_type,
        strategy_version="1.1.0" if config is not None else "1.0.0",
        market_data_timestamp=market_ts,
        indicators=indicators,
        satisfied_rules=satisfied,
        unsatisfied_rules=unsatisfied,
        supporting_evidence=evidence,
        counterarguments=counterarguments,
        risks=risks,
        invalidation_conditions=invalidation,
        data_quality=data_quality,
        applied_config=cfg,
        active_signals=cfg.enabled_signal_labels(),
    )
