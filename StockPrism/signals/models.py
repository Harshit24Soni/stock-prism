import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field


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
    disclaimer: str = (
        "Stock Prism technical signals are deterministic mathematical evaluations for personal research "
        "and decision support only. They do not constitute financial advice, buy/sell recommendations, "
        "or guarantees of profit. Past performance and technical indicators do not predict future returns."
    )

