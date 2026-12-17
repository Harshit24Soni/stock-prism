import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field, model_validator


class SignalTypeEnum(str, Enum):
    ENTRY_CANDIDATE = "ENTRY_CANDIDATE"
    EXIT_SIGNAL = "EXIT_SIGNAL"
    NEUTRAL_OBSERVATION = "NEUTRAL_OBSERVATION"
    DATA_INSUFFICIENT = "DATA_INSUFFICIENT"


class TechnicalSignalEnum(str, Enum):
    BUY_CANDIDATE = "BUY_CANDIDATE"
    SELL_CANDIDATE = "SELL_CANDIDATE"
    HOLD = "HOLD"
    AVOID = "AVOID"
    UNAVAILABLE = "UNAVAILABLE"


class SignalConfig(BaseModel):
    """User-configurable selection and parameters for deterministic technical signals."""

    # Signal activation toggles
    use_ema_short: bool = True
    use_sma_medium: bool = True
    use_sma_long: bool = True
    use_rsi: bool = True
    use_macd: bool = True
    use_volume: bool = True
    use_atr: bool = True

    # Moving average periods
    ema_short_period: int = Field(default=20, ge=2, le=200)
    sma_medium_period: int = Field(default=50, ge=5, le=300)
    sma_long_period: int = Field(default=200, ge=10, le=500)

    # RSI parameters
    rsi_period: int = Field(default=14, ge=2, le=100)
    rsi_oversold: float = Field(default=30.0, ge=5.0, le=50.0)
    rsi_constructive_min: float = Field(default=40.0, ge=10.0, le=65.0)
    rsi_overbought: float = Field(default=70.0, ge=50.0, le=95.0)

    # MACD parameters
    macd_fast: int = Field(default=12, ge=2, le=100)
    macd_slow: int = Field(default=26, ge=5, le=200)
    macd_signal: int = Field(default=9, ge=2, le=50)

    # Volume parameters
    volume_period: int = Field(default=20, ge=2, le=200)
    volume_min_ratio: float = Field(default=1.0, ge=0.1, le=10.0)
    volume_require_confirmation: bool = False

    # Volatility (ATR) parameters
    atr_period: int = Field(default=14, ge=2, le=100)
    atr_max_volatility_ratio: float = Field(default=0.05, ge=0.005, le=0.50)
    atr_avoid_high_volatility: bool = False

    @model_validator(mode="after")
    def validate_cross_fields(self) -> "SignalConfig":
        if self.macd_fast >= self.macd_slow:
            raise ValueError("macd_fast must be strictly less than macd_slow.")
        if self.rsi_oversold > self.rsi_constructive_min:
            raise ValueError("rsi_oversold must be less than or equal to rsi_constructive_min.")
        if self.rsi_constructive_min >= self.rsi_overbought:
            raise ValueError("rsi_constructive_min must be strictly less than rsi_overbought.")
        return self

    def enabled_signal_labels(self) -> List[str]:
        labels: List[str] = []
        if self.use_ema_short:
            labels.append(f"EMA ({self.ema_short_period})")
        if self.use_sma_medium:
            labels.append(f"SMA ({self.sma_medium_period})")
        if self.use_sma_long:
            labels.append(f"SMA ({self.sma_long_period})")
        if self.use_rsi:
            labels.append(f"RSI ({self.rsi_period})")
        if self.use_macd:
            labels.append(f"MACD ({self.macd_fast},{self.macd_slow},{self.macd_signal})")
        if self.use_volume:
            labels.append(f"Volume ({self.volume_period}, >= {self.volume_min_ratio:g}x)")
        if self.use_atr:
            labels.append(f"ATR ({self.atr_period}, <= {self.atr_max_volatility_ratio:.1%})")
        return labels


class IndicatorValues(BaseModel):
    current_price: float
    sma_20: Optional[float] = None
    sma_50: Optional[float] = None
    sma_200: Optional[float] = None
    ema_20: Optional[float] = None
    ema_50: Optional[float] = None
    rsi_14: Optional[float] = None
    macd: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_histogram: Optional[float] = None
    atr_14: Optional[float] = None
    volume: Optional[int] = None
    volume_sma_20: Optional[float] = None
    volume_ratio: Optional[float] = None


class DataQuality(BaseModel):
    total_bars: int
    valid_bars: int
    has_sufficient_history_for_sma200: bool
    warnings: List[str] = Field(default_factory=list)


class TechnicalSignalResponse(BaseModel):
    ticker: str
    company_name: str
    timeframe: str = "1d"
    signal: TechnicalSignalEnum
    signal_type: SignalTypeEnum
    strategy_version: str = "1.0.0"
    market_data_timestamp: str
    calculation_timestamp: str = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat()
    )
    indicators: IndicatorValues
    satisfied_rules: List[str] = Field(default_factory=list)
    unsatisfied_rules: List[str] = Field(default_factory=list)
    supporting_evidence: List[str] = Field(default_factory=list)
    counterarguments: List[str] = Field(default_factory=list)
    risks: List[str] = Field(default_factory=list)
    invalidation_conditions: List[str] = Field(default_factory=list)
    data_quality: DataQuality
    applied_config: SignalConfig = Field(default_factory=SignalConfig)
    active_signals: List[str] = Field(default_factory=list)
    disclaimer: str = (
        "Stock Prism technical signals are deterministic mathematical evaluations for personal research "
        "and decision support only. They do not constitute financial advice, buy/sell recommendations, "
        "or guarantees of profit. Past performance and technical indicators do not predict future returns."
    )

