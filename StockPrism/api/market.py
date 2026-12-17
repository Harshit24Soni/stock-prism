import datetime
import os
import requests
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import List, Optional
from StockPrism.utils.tools import _run_with_timeout, DEFAULT_TOOL_TIMEOUT, DEFAULT_HEADERS
from StockPrism.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter()


# --------------------------------------------------------------------------------
# Pydantic Schemas for Market API
# --------------------------------------------------------------------------------
class MarketIndexItem(BaseModel):
    symbol: str
    name: str
    price: float
    change: float
    percent_change: float
    previous_close: float
    currency: str = "INR"
    exchange: str
    timestamp: str
    provider: str = "Yahoo Finance (Delayed)"


class MarketOverviewResponse(BaseModel):
    indices: List[MarketIndexItem]
    market_status: str  # "Open" | "Closed"
    market_hours_note: str
    provider: str = "Yahoo Finance (Delayed)"


class StockQuoteResponse(BaseModel):
    symbol: str
    name: str
    price: float
    change: float
    percent_change: float
    previous_close: float
    open: Optional[float] = None
    day_high: Optional[float] = None
    day_low: Optional[float] = None
    currency: str = "INR"
    exchange: str = "NSE"
    timestamp: str
    provider: str = "Yahoo Finance (Delayed)"


class HistoricalPoint(BaseModel):
    date: str
    close: float
    open: float
    high: float
    low: float
    volume: int


class HistoricalSeriesResponse(BaseModel):
    symbol: str
    name: str
    period: str
    currency: str
    provider: str = "Yahoo Finance (Delayed)"
    points: List[HistoricalPoint]


class SearchResultItem(BaseModel):
    symbol: str
    name: str
    exchange: str
    quote_type: str
    currency: Optional[str] = None
    disambiguation_hint: Optional[str] = None


class SearchResponse(BaseModel):
    query: str
    results: List[SearchResultItem]


# --------------------------------------------------------------------------------
# Market Status Helper (NSE / BSE IST Trading Hours)
# --------------------------------------------------------------------------------
def get_indian_market_status() -> tuple[str, str]:
    """Calculates if NSE/BSE is currently Open (Mon-Fri 09:15 - 15:30 IST)"""
    utc_now = datetime.datetime.now(datetime.timezone.utc)
    # IST is UTC + 5:30
    ist_offset = datetime.timedelta(hours=5, minutes=30)
    ist_now = utc_now + ist_offset

    weekday = ist_now.weekday()  # Mon=0, Fri=4, Sat=5, Sun=6
    time_min = ist_now.hour * 60 + ist_now.minute

    # Regular trading hours: 09:15 AM (555 min) to 03:30 PM (930 min) IST
    is_open = (weekday < 5) and (555 <= time_min <= 930)

    status = "Open" if is_open else "Closed"
    note = "Regular NSE/BSE Trading Hours: Mon-Fri 09:15 - 15:30 IST"
    return status, note


# --------------------------------------------------------------------------------
# Route 1: Market Overview (NIFTY 50 and SENSEX)
# --------------------------------------------------------------------------------
@router.get("/overview", response_model=MarketOverviewResponse)
def get_market_overview():
    """Returns real-time/delayed overview metrics for NIFTY 50 and SENSEX."""
    index_configs = [
        {"symbol": "^NSEI", "name": "NIFTY 50", "exchange": "NSE"},
        {"symbol": "^BSESN", "name": "SENSEX", "exchange": "BSE"},
    ]

    items = []

    for cfg in index_configs:
        sym = cfg["symbol"]

        def _fetch_index():
            import yfinance as yf
            ticker = yf.Ticker(sym)
            # Fetch last 5 days to ensure at least 2 trading days are available
            hist = ticker.history(period="5d", interval="1d")
            return hist

        try:
            hist = _run_with_timeout(_fetch_index, timeout=DEFAULT_TOOL_TIMEOUT)
            if hist is not None and not hist.empty and len(hist) >= 1:
                current_price = float(hist["Close"].iloc[-1])
                if len(hist) >= 2:
                    prev_close = float(hist["Close"].iloc[-2])
                else:
                    prev_close = float(hist["Open"].iloc[-1])

                change = round(current_price - prev_close, 2)
                percent_change = round((change / prev_close) * 100, 2) if prev_close else 0.0
                ts = hist.index[-1].strftime("%Y-%m-%d %H:%M:%S")

                items.append(
                    MarketIndexItem(
                        symbol=sym,
                        name=cfg["name"],
                        price=round(current_price, 2),
                        change=change,
                        percent_change=percent_change,
                        previous_close=round(prev_close, 2),
                        currency="INR",
                        exchange=cfg["exchange"],
                        timestamp=ts,
                    )
                )
        except Exception as exc:
            logger.warning(f"Could not retrieve market overview index {sym}: {exc}")

    status, note = get_indian_market_status()
    return MarketOverviewResponse(
        indices=items,
        market_status=status,
        market_hours_note=note,
    )


# --------------------------------------------------------------------------------
# Route 2: Stock Search with Jio & Equity Disambiguation
# --------------------------------------------------------------------------------
@router.get("/search", response_model=SearchResponse)
def search_stocks(q: str = Query(..., min_length=1, description="Company name or ticker to search")):
    """Searches for stock tickers with disambiguation support."""
    clean_q = q.strip()
    if not clean_q:
        return SearchResponse(query=q, results=[])

    def _fetch_search():
        url = "https://query2.finance.yahoo.com/v1/finance/search"
        params = {
            "q": clean_q,
            "quotesCount": 10,
            "newsCount": 0,
            "enableFuzzyQuery": "false",
        }
        res = requests.get(url, headers=DEFAULT_HEADERS, params=params, timeout=DEFAULT_TOOL_TIMEOUT)
        if res.status_code == 200:
            return res.json().get("quotes", [])
        return []

    try:
        raw_quotes = _run_with_timeout(_fetch_search, timeout=DEFAULT_TOOL_TIMEOUT) or []
    except Exception as exc:
        logger.error(f"Search failed for '{clean_q}': {exc}")
        raw_quotes = []

    results = []
    seen_symbols = set()
    clean_lower = clean_q.lower()

    # Sort equity / ETF / Index first
    valid_types = {"EQUITY", "ETF", "INDEX"}
    filtered_quotes = [q for q in raw_quotes if q.get("quoteType") in valid_types]
    pool = filtered_quotes if filtered_quotes else raw_quotes

    for item in pool:
        symbol = item.get("symbol", "").strip()
        if not symbol or symbol in seen_symbols:
            continue
        seen_symbols.add(symbol)

        name = item.get("shortname") or item.get("longname") or symbol
        exchange = item.get("exchange", "UNKNOWN")
        quote_type = item.get("quoteType", "EQUITY")

        hint = None
        if "jio" in clean_lower:
            if "JIOFIN" in symbol:
                hint = "Jio Financial Services (Listed on NSE/BSE)"
            elif "JPL" in symbol:
                hint = "Jio Platforms (Unlisted / Non-traded equity tracker)"

        results.append(
            SearchResultItem(
                symbol=symbol,
                name=name,
                exchange=exchange,
                quote_type=quote_type,
                disambiguation_hint=hint,
            )
        )

    return SearchResponse(query=clean_q, results=results)


# --------------------------------------------------------------------------------
# Route 3: Verified Stock Quote
# --------------------------------------------------------------------------------
@router.get("/quote", response_model=StockQuoteResponse)
def get_stock_quote(symbol: str = Query(..., min_length=1, description="Ticker symbol")):
    """Returns verified current quote, price change, and day high/low."""
    clean_sym = symbol.strip().upper()

    def _fetch():
        import yfinance as yf
        t = yf.Ticker(clean_sym)
        hist = t.history(period="5d", interval="1d")
        info = None
        try:
            info = t.info or {}
        except Exception:
            info = {}
        return hist, info

    try:
        hist, info = _run_with_timeout(_fetch, timeout=DEFAULT_TOOL_TIMEOUT)
    except TimeoutError:
        raise HTTPException(status_code=504, detail=f"Market data request for {clean_sym} timed out.")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to fetch market quote for {clean_sym}: {str(exc)}")

    if hist is None or hist.empty:
        raise HTTPException(status_code=404, detail=f"No quote data found for symbol '{clean_sym}'.")

    current_price = float(hist["Close"].iloc[-1])
    if len(hist) >= 2:
        prev_close = float(hist["Close"].iloc[-2])
    else:
        prev_close = float(hist["Open"].iloc[-1])

    change = round(current_price - prev_close, 2)
    percent_change = round((change / prev_close) * 100, 2) if prev_close else 0.0

    day_open = round(float(hist["Open"].iloc[-1]), 2)
    day_high = round(float(hist["High"].iloc[-1]), 2)
    day_low = round(float(hist["Low"].iloc[-1]), 2)
    ts = hist.index[-1].strftime("%Y-%m-%d %H:%M:%S")

    # Meta
    name = (info.get("shortName") or info.get("longName") or clean_sym).strip()
    currency = info.get("currency", "INR" if clean_sym.endswith((".NS", ".BO")) else "USD")
    exchange = info.get("exchange", "NSE" if clean_sym.endswith(".NS") else ("BSE" if clean_sym.endswith(".BO") else "US"))

    return StockQuoteResponse(
        symbol=clean_sym,
        name=name,
        price=round(current_price, 2),
        change=change,
        percent_change=percent_change,
        previous_close=round(prev_close, 2),
        open=day_open,
        day_high=day_high,
        day_low=day_low,
        currency=currency,
        exchange=exchange,
        timestamp=ts,
    )


# --------------------------------------------------------------------------------
# Route 4: Historical Series for Interactive Chart
# --------------------------------------------------------------------------------
@router.get("/history", response_model=HistoricalSeriesResponse)
def get_stock_history(
    symbol: str = Query(..., min_length=1, description="Ticker symbol"),
    period: str = Query("1mo", pattern="^(1mo|3mo|6mo|1y)$", description="History timeframe"),
):
    """Returns chronological date, close price, and volume points for chart rendering."""
    clean_sym = symbol.strip().upper()

    def _fetch():
        import yfinance as yf
        t = yf.Ticker(clean_sym)
        hist = t.history(period=period, interval="1d")
        name = clean_sym
        currency = "INR" if clean_sym.endswith((".NS", ".BO")) else "USD"
        try:
            name = t.info.get("shortName") or t.info.get("longName") or clean_sym
            currency = t.info.get("currency") or currency
        except Exception:
            pass
        return hist, name, currency

    try:
        hist, name, currency = _run_with_timeout(_fetch, timeout=DEFAULT_TOOL_TIMEOUT)
    except TimeoutError:
        raise HTTPException(status_code=504, detail=f"Historical data lookup for {clean_sym} timed out.")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to fetch history for {clean_sym}: {str(exc)}")

    if hist is None or hist.empty:
        return HistoricalSeriesResponse(
            symbol=clean_sym,
            name=name,
            period=period,
            currency=currency,
            points=[],
        )

    points = []
    for idx_date, row in hist.iterrows():
        date_str = idx_date.strftime("%Y-%m-%d")
        points.append(
            HistoricalPoint(
                date=date_str,
                close=round(float(row["Close"]), 2),
                open=round(float(row["Open"]), 2),
                high=round(float(row["High"]), 2),
                low=round(float(row["Low"]), 2),
                volume=int(row.get("Volume", 0)),
            )
        )

    return HistoricalSeriesResponse(
        symbol=clean_sym,
        name=name,
        period=period,
        currency=currency,
        points=points,
    )
