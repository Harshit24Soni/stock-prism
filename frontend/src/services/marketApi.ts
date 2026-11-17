// Market API client for Phase 1 Market Dashboard

export interface MarketIndexItem {
  symbol: string
  name: string
  price: number
  change: number
  percent_change: number
  previous_close: number
  currency: string
  exchange: string
  timestamp: string
  provider: string
}

export interface MarketOverviewResponse {
  indices: MarketIndexItem[]
  market_status: 'Open' | 'Closed'
  market_hours_note: string
  provider: string
}

export interface StockQuoteResponse {
  symbol: string
  name: string
  price: number
  change: number
  percent_change: number
  previous_close: number
  open?: number
  day_high?: number
  day_low?: number
  currency: string
  exchange: string
  timestamp: string
  provider: string
}

export interface HistoricalPoint {
  date: string
  close: number
  open: number
  high: number
  low: number
  volume: number
}

export interface HistoricalSeriesResponse {
  symbol: string
  name: string
  period: '1mo' | '3mo' | '6mo' | '1y'
  currency: string
  provider: string
  points: HistoricalPoint[]
}

export interface SearchResultItem {
  symbol: string
  name: string
  exchange: string
  quote_type: string
  currency?: string
  disambiguation_hint?: string
}

export interface SearchResponse {
  query: string
  results: SearchResultItem[]
}

const getApiBaseUrl = (): string => {
  const envUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000'
  return envUrl.replace(/\/api\/chat\/?$/, '')
}

export async function fetchMarketOverview(signal?: AbortSignal): Promise<MarketOverviewResponse> {
  const baseUrl = getApiBaseUrl()
  const res = await fetch(`${baseUrl}/api/market/overview`, { signal })
  if (!res.ok) {
    throw new Error(`Failed to fetch market overview (HTTP ${res.status})`)
  }
  return res.json()
}

export async function fetchStockQuote(symbol: string, signal?: AbortSignal): Promise<StockQuoteResponse> {
  const baseUrl = getApiBaseUrl()
  const res = await fetch(`${baseUrl}/api/market/quote?symbol=${encodeURIComponent(symbol.trim())}`, { signal })
  if (!res.ok) {
    if (res.status === 404) {
      throw new Error(`Symbol '${symbol}' not found. Please verify ticker.`)
    }
    throw new Error(`Failed to fetch quote for ${symbol} (HTTP ${res.status})`)
  }
  return res.json()
}

export async function fetchStockHistory(
  symbol: string,
  period: '1mo' | '3mo' | '6mo' | '1y' = '1mo',
  signal?: AbortSignal
): Promise<HistoricalSeriesResponse> {
  const baseUrl = getApiBaseUrl()
  const res = await fetch(
    `${baseUrl}/api/market/history?symbol=${encodeURIComponent(symbol.trim())}&period=${period}`,
    { signal }
  )
  if (!res.ok) {
    throw new Error(`Failed to fetch history for ${symbol} (HTTP ${res.status})`)
  }
  return res.json()
}

export async function searchStocks(query: string, signal?: AbortSignal): Promise<SearchResponse> {
  if (!query.trim()) {
    return { query, results: [] }
  }
  const baseUrl = getApiBaseUrl()
  const res = await fetch(`${baseUrl}/api/market/search?q=${encodeURIComponent(query.trim())}`, { signal })
  if (!res.ok) {
    throw new Error(`Search failed (HTTP ${res.status})`)
  }
  return res.json()
}

// --------------------------------------------------------------------------------
// Phase 2 Technical Signal Engine Types & Client
// --------------------------------------------------------------------------------
export type TechnicalSignalType = 'BUY_CANDIDATE' | 'SELL_CANDIDATE' | 'HOLD' | 'AVOID' | 'UNAVAILABLE'
export type SignalCategoryType = 'ENTRY_CANDIDATE' | 'EXIT_SIGNAL' | 'NEUTRAL_OBSERVATION' | 'DATA_INSUFFICIENT'

export interface TechnicalIndicatorValues {
  current_price: number
  sma_20?: number | null
  sma_50?: number | null
  sma_200?: number | null
  ema_20?: number | null
  ema_50?: number | null
  rsi_14?: number | null
  macd?: number | null
  macd_signal?: number | null
  macd_histogram?: number | null
  atr_14?: number | null
  volume?: number | null
  volume_sma_20?: number | null
  volume_ratio?: number | null
}

export interface DataQualityReport {
  total_bars: number
  valid_bars: number
  has_sufficient_history_for_sma200: boolean
  warnings: string[]
}

export interface TechnicalSignalResponse {
  ticker: string
  company_name: string
  timeframe: string
  signal: TechnicalSignalType
  signal_type: SignalCategoryType
  strategy_version: string
  market_data_timestamp: string
  calculation_timestamp: string
  indicators: TechnicalIndicatorValues
  satisfied_rules: string[]
  unsatisfied_rules: string[]
  supporting_evidence: string[]
  counterarguments: string[]
  risks: string[]
  invalidation_conditions: string[]
  data_quality: DataQualityReport
  disclaimer: string
}

export async function fetchTechnicalSignal(symbol: string, signal?: AbortSignal): Promise<TechnicalSignalResponse> {
  const baseUrl = getApiBaseUrl()
  const res = await fetch(`${baseUrl}/api/signals/analyze?symbol=${encodeURIComponent(symbol.trim())}`, { signal })
  if (!res.ok) {
    throw new Error(`Failed to fetch technical signals for ${symbol} (HTTP ${res.status})`)
  }
  return res.json()
}


