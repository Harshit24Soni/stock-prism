import numpy as np
import pandas as pd
from typing import Optional, Tuple


def calculate_sma(series: pd.Series, period: int) -> pd.Series:
    """
    Computes Simple Moving Average (SMA) over a given period.
    Returns NaN for any index with fewer than `period` valid historical bars.
    """
    if len(series) < period or period <= 0:
        return pd.Series(np.nan, index=series.index)
    return series.rolling(window=period, min_periods=period).mean()


def calculate_ema(series: pd.Series, period: int) -> pd.Series:
    """
    Computes Exponential Moving Average (EMA) over a given period.
    Uses alpha = 2 / (period + 1). Bars prior to `period - 1` are masked as NaN.
    """
    if len(series) < period or period <= 0:
        return pd.Series(np.nan, index=series.index)

    ema = series.ewm(span=period, adjust=False).mean()
    # Mask out leading values where fewer than `period` data points were observed
    ema.iloc[: period - 1] = np.nan
    return ema


def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """
    Computes Relative Strength Index (RSI) using J. Welles Wilder's smoothing technique.
    Strictly bounded between 0.0 and 100.0.
    Returns NaN for any index with fewer than `period + 1` historical bars.
    """
    n = len(series)
    rsi_series = pd.Series(np.nan, index=series.index, dtype=float)

    if n <= period or period <= 0:
        return rsi_series

    # Calculate price changes
    delta = series.diff().values

    gains = np.where(delta > 0, delta, 0.0)
    losses = np.where(delta < 0, -delta, 0.0)

    # Initial average gain and loss over the first `period` delta bars (indices 1 to period)
    avg_gain = np.mean(gains[1 : period + 1])
    avg_loss = np.mean(losses[1 : period + 1])

    if avg_loss == 0.0 and avg_gain == 0.0:
        rsi_series.iloc[period] = 50.0
    elif avg_loss == 0.0:
        rsi_series.iloc[period] = 100.0
    elif avg_gain == 0.0:
        rsi_series.iloc[period] = 0.0
    else:
        rs = avg_gain / avg_loss
        rsi_series.iloc[period] = 100.0 - (100.0 / (1.0 + rs))

    # Wilder's smoothing for subsequent periods
    for i in range(period + 1, n):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period

        if avg_loss == 0.0 and avg_gain == 0.0:
            rsi_series.iloc[i] = 50.0
        elif avg_loss == 0.0:
            rsi_series.iloc[i] = 100.0
        elif avg_gain == 0.0:
            rsi_series.iloc[i] = 0.0
        else:
            rs = avg_gain / avg_loss
            rsi_series.iloc[i] = 100.0 - (100.0 / (1.0 + rs))

    return rsi_series


def calculate_macd(
    series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """
    Computes Moving Average Convergence Divergence (MACD).
    Returns (macd_line, signal_line, histogram).
    - macd_line = EMA(fast) - EMA(slow)
    - signal_line = EMA(macd_line, signal)
    - histogram = macd_line - signal_line
    """
    if len(series) < slow or fast >= slow:
        nan_s = pd.Series(np.nan, index=series.index)
        return nan_s, nan_s, nan_s

    fast_ema = calculate_ema(series, fast)
    slow_ema = calculate_ema(series, slow)
    macd_line = fast_ema - slow_ema

    # For signal line, only compute EMA on valid MACD values
    valid_macd = macd_line.dropna()
    if len(valid_macd) < signal:
        nan_s = pd.Series(np.nan, index=series.index)
        return macd_line, nan_s, nan_s

    valid_signal = calculate_ema(valid_macd, signal)
    signal_line = valid_signal.reindex(series.index)
    histogram = macd_line - signal_line

    return macd_line, signal_line, histogram


def calculate_atr(
    high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14
) -> pd.Series:
    """
    Computes Average True Range (ATR) using Wilder's smoothing.
    TR = max(High - Low, |High - PrevClose|, |Low - PrevClose|)
    """
    n = len(close)
    atr_series = pd.Series(np.nan, index=close.index, dtype=float)

    if n < period or period <= 0:
        return atr_series

    h = high.values
    l = low.values
    c = close.values

    # True range computation
    tr = np.zeros(n, dtype=float)
    tr[0] = h[0] - l[0]

    for i in range(1, n):
        tr1 = h[i] - l[i]
        tr2 = abs(h[i] - c[i - 1])
        tr3 = abs(l[i] - c[i - 1])
        tr[i] = max(tr1, tr2, tr3)

    # Initial ATR is simple average of first `period` TR values
    atr_val = np.mean(tr[:period])
    atr_series.iloc[period - 1] = atr_val

    # Wilder's smoothing
    for i in range(period, n):
        atr_val = (atr_val * (period - 1) + tr[i]) / period
        atr_series.iloc[i] = atr_val

    return atr_series


def calculate_volume_metrics(
    volume: pd.Series, period: int = 20
) -> Tuple[Optional[float], Optional[float]]:
    """
    Computes 20-period Volume SMA and current Volume Ratio (current_volume / volume_sma_20).
    Returns (volume_sma, volume_ratio).
    """
    if len(volume) < period or period <= 0:
        return None, None

    vol_sma_series = calculate_sma(volume.astype(float), period)
    latest_sma = vol_sma_series.iloc[-1]

    if pd.isna(latest_sma) or latest_sma <= 0:
        return None, None

    latest_vol = float(volume.iloc[-1])
    ratio = round(latest_vol / latest_sma, 2)
    return round(float(latest_sma), 2), ratio

