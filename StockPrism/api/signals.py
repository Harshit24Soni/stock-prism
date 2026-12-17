from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from StockPrism.signals.models import TechnicalSignalResponse, SignalConfig
from StockPrism.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter()


class SignalAnalyzeRequest(BaseModel):
    symbol: str = Field(..., min_length=1, description="Stock ticker symbol (e.g. AAPL, RELIANCE.NS, JIOFIN.NS)")
    config: Optional[SignalConfig] = Field(
        default=None,
        description="Optional customized technical signal selection and indicator parameters",
    )


def _run_signal_analysis(symbol: str, config: Optional[SignalConfig] = None) -> TechnicalSignalResponse:
    clean_sym = symbol.strip().upper()
    if not clean_sym:
        raise HTTPException(status_code=400, detail="A valid ticker symbol must be provided.")

    try:
        from StockPrism.signals.engine import analyze_stock_signals

        return analyze_stock_signals(clean_sym, config=config)
    except TimeoutError:
        logger.warning(f"Technical signal analysis for {clean_sym} timed out.")
        raise HTTPException(status_code=504, detail=f"Market data request for {clean_sym} timed out.")
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Error computing technical signals for {clean_sym}: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to analyze technical signals for {clean_sym}: {str(exc)}")


@router.get("/analyze", response_model=TechnicalSignalResponse)
def analyze_technical_signals(
    symbol: str = Query(..., min_length=1, description="Stock ticker symbol (e.g. AAPL, RELIANCE.NS, JIOFIN.NS)"),
):
    """
    Computes deterministic technical indicators (SMA 20/50/200, EMA 20/50, RSI 14,
    MACD, ATR 14, Volume Ratio) and evaluates transparent strategy rules
    (BUY CANDIDATE, SELL CANDIDATE, HOLD, AVOID, UNAVAILABLE).
    """
    return _run_signal_analysis(symbol)


@router.post("/analyze", response_model=TechnicalSignalResponse)
def analyze_technical_signals_custom(payload: SignalAnalyzeRequest):
    """
    Computes deterministic technical indicators and rule evaluations using
    a user-customized selection of active signals, periods, and thresholds.
    """
    return _run_signal_analysis(payload.symbol, config=payload.config)

