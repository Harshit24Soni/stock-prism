from fastapi import APIRouter, HTTPException, Query
from StockPrism.signals.models import TechnicalSignalResponse
from StockPrism.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.get("/analyze", response_model=TechnicalSignalResponse)
def analyze_technical_signals(
    symbol: str = Query(..., min_length=1, description="Stock ticker symbol (e.g. AAPL, RELIANCE.NS, JIOFIN.NS)"),
):
    """
    Computes deterministic technical indicators (SMA 20/50/200, EMA 20/50, RSI 14,
    MACD, ATR 14, Volume Ratio) and evaluates transparent strategy rules
    (BUY CANDIDATE, SELL CANDIDATE, HOLD, AVOID, UNAVAILABLE).
    """
    clean_sym = symbol.strip().upper()
    if not clean_sym:
        raise HTTPException(status_code=400, detail="A valid ticker symbol must be provided.")

    try:
        from StockPrism.signals.engine import analyze_stock_signals

        signal_response = analyze_stock_signals(clean_sym)
        return signal_response
    except TimeoutError:
        logger.warning(f"Technical signal analysis for {clean_sym} timed out.")
        raise HTTPException(status_code=504, detail=f"Market data request for {clean_sym} timed out.")
    except Exception as exc:
        logger.error(f"Error computing technical signals for {clean_sym}: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to analyze technical signals for {clean_sym}: {str(exc)}")

