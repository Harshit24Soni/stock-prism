import React, { useState, useEffect } from 'react'
import {
  fetchStockQuote,
  fetchStockHistory,
  fetchTechnicalSignal,
  DEFAULT_SIGNAL_CONFIG,
  type StockQuoteResponse,
  type HistoricalPoint,
  type TechnicalSignalResponse,
  type SignalConfig,
} from '../services/marketApi'
import { watchlistService } from '../services/watchlistService'
import { signalGroupService } from '../services/signalGroupService'
import { PriceChart, type Timeframe } from './PriceChart'
import { TechnicalSignalCard } from './TechnicalSignalCard'

interface StockDetailProps {
  symbol: string
  onClose?: () => void
  onAskAI?: (promptText: string) => void
  onWatchlistChanged?: () => void
}

export const StockDetail: React.FC<StockDetailProps> = ({
  symbol,
  onClose,
  onAskAI,
  onWatchlistChanged,
}) => {
  const [quote, setQuote] = useState<StockQuoteResponse | null>(null)
  const [historyPoints, setHistoryPoints] = useState<HistoricalPoint[]>([])
  const [period, setPeriod] = useState<Timeframe>('1mo')

  const [signalData, setSignalData] = useState<TechnicalSignalResponse | null>(null)
  const [loadingQuote, setLoadingQuote] = useState(true)
  const [loadingHistory, setLoadingHistory] = useState(true)
  const [loadingSignal, setLoadingSignal] = useState(true)

  const [errorQuote, setErrorQuote] = useState<string | null>(null)
  const [errorHistory, setErrorHistory] = useState<string | null>(null)
  const [errorSignal, setErrorSignal] = useState<string | null>(null)

  const [isWatched, setIsWatched] = useState(() => watchlistService.isWatched(symbol))
  const [currentSymbol, setCurrentSymbol] = useState(symbol)
  const [currentPeriod, setCurrentPeriod] = useState(period)
  const [signalConfig, setSignalConfig] = useState<SignalConfig>(() => signalGroupService.getActiveConfig())
  const [activeGroupId, setActiveGroupId] = useState<string | null>(() => signalGroupService.getActiveGroupId())

  // Adjust state during render when props change (React-recommended pattern)
  if (currentSymbol !== symbol) {
    setCurrentSymbol(symbol)
    setQuote(null)
    setHistoryPoints([])
    setSignalData(null)
    setLoadingQuote(true)
    setLoadingHistory(true)
    setLoadingSignal(true)
    setErrorQuote(null)
    setErrorHistory(null)
    setErrorSignal(null)
    setIsWatched(watchlistService.isWatched(symbol))
  }

  if (currentPeriod !== period) {
    setCurrentPeriod(period)
    setLoadingHistory(true)
    setErrorHistory(null)
  }

  // Fetch Quote
  useEffect(() => {
    let isCancelled = false
    const controller = new AbortController()

    fetchStockQuote(symbol, controller.signal)
      .then(data => {
        if (!isCancelled) {
          setQuote(data)
          setLoadingQuote(false)
        }
      })
      .catch(err => {
        if (!isCancelled) {
          if (err instanceof DOMException && err.name === 'AbortError') return
          setErrorQuote(err.message || 'Failed to fetch quote')
          setLoadingQuote(false)
        }
      })

    return () => {
      isCancelled = true
      controller.abort()
    }
  }, [symbol])

  // Fetch History on symbol or period change
  useEffect(() => {
    let isCancelled = false
    const controller = new AbortController()

    fetchStockHistory(symbol, period, controller.signal)
      .then(data => {
        if (!isCancelled) {
          setHistoryPoints(data.points || [])
          setLoadingHistory(false)
        }
      })
      .catch(err => {
        if (!isCancelled) {
          if (err instanceof DOMException && err.name === 'AbortError') return
          setErrorHistory(err.message || 'Failed to fetch history')
          setLoadingHistory(false)
        }
      })

    return () => {
      isCancelled = true
      controller.abort()
    }
  }, [symbol, period])

  // Fetch Technical Signals on symbol or active signal config change
  useEffect(() => {
    let isCancelled = false
    const controller = new AbortController()
    const isDefault = signalGroupService.configsEqual(signalConfig, DEFAULT_SIGNAL_CONFIG)

    fetchTechnicalSignal(symbol, controller.signal, isDefault ? undefined : signalConfig)
      .then(data => {
        if (!isCancelled) {
          setSignalData(data)
          setLoadingSignal(false)
        }
      })
      .catch(err => {
        if (!isCancelled) {
          if (err instanceof DOMException && err.name === 'AbortError') return
          setErrorSignal(err.message || 'Failed to fetch technical signals')
          setLoadingSignal(false)
        }
      })

    return () => {
      isCancelled = true
      controller.abort()
    }
  }, [symbol, signalConfig])

  const handleApplySignalConfig = (nextConfig: SignalConfig, nextGroupId: string | null) => {
    signalGroupService.saveActiveConfig(nextConfig)
    signalGroupService.setActiveGroupId(nextGroupId)
    setActiveGroupId(nextGroupId)
    if (!signalGroupService.configsEqual(signalConfig, nextConfig)) {
      setLoadingSignal(true)
      setErrorSignal(null)
      setSignalConfig(nextConfig)
    }
  }

  const toggleWatchlist = () => {
    if (isWatched) {
      watchlistService.removeFromWatchlist(symbol)
      setIsWatched(false)
    } else {
      watchlistService.addToWatchlist({
        symbol,
        name: quote?.name || symbol,
        exchange: quote?.exchange || 'NSE',
        currency: quote?.currency || 'INR',
      })
      setIsWatched(true)
    }
    if (onWatchlistChanged) {
      onWatchlistChanged()
    }
  }

  const handleAskAI = () => {
    if (onAskAI) {
      onAskAI(`Analyze ${quote?.name || symbol} (${symbol}) technical setup, price trends, and key risk factors.`)
    }
  }

  const currSymbol = quote?.currency === 'USD' ? '$' : '₹'
  const formatNum = (val: number | null | undefined, digits = 2): string =>
    typeof val === 'number' && Number.isFinite(val) ? val.toFixed(digits) : '—'
  const hasPrice = typeof quote?.price === 'number' && Number.isFinite(quote.price)
  const hasChange = typeof quote?.change === 'number' && Number.isFinite(quote.change)
  const hasPctChange = typeof quote?.percent_change === 'number' && Number.isFinite(quote.percent_change)
  const isPositive = (quote?.change ?? 0) >= 0

  return (
    <div className="prism-stock-detail">
      {/* Header Bar */}
      <div className="prism-stock-detail__header">
        <div className="prism-stock-detail__title-area">
          {onClose && (
            <button className="prism-back-btn" onClick={onClose} title="Back to overview">
              ← Back
            </button>
          )}
          <div>
            <h1 className="prism-stock-title">
              {loadingQuote ? 'Loading...' : (quote?.name || symbol)}
            </h1>
            <div className="prism-stock-tags">
              <span className="prism-badge prism-badge--symbol">{symbol}</span>
              {quote && <span className="prism-badge prism-badge--exchange">{quote.exchange}</span>}
              {quote && <span className="prism-badge prism-badge--curr">{quote.currency}</span>}
            </div>
          </div>
        </div>

        <div className="prism-stock-detail__actions">
          <button
            className={`prism-btn ${isWatched ? 'prism-btn--watched' : 'prism-btn--secondary'}`}
            onClick={toggleWatchlist}
          >
            {isWatched ? '✓ In Watchlist' : '★ Add to Watchlist'}
          </button>

          {onAskAI && (
            <button className="prism-btn prism-btn--primary" onClick={handleAskAI}>
              💬 Ask AI Assistant
            </button>
          )}
        </div>
      </div>

      {/* Quote Price Bar */}
      {quote && (
        <div className="prism-quote-strip">
          <div className="prism-quote-strip__price-box">
            <span className="prism-quote-strip__price">
              {hasPrice ? `${currSymbol}${formatNum(quote.price)}` : (typeof quote.previous_close === 'number' && Number.isFinite(quote.previous_close) ? `${currSymbol}${formatNum(quote.previous_close)}` : '—')}
            </span>
            <div
              className={`prism-pill ${
                isPositive ? 'prism-pill--positive' : 'prism-pill--negative'
              }`}
            >
              <span>{hasChange ? (isPositive ? '▲' : '▼') : '•'}</span>
              <span>
                {hasChange
                  ? `${isPositive ? '+' : ''}${formatNum(quote.change)} (${hasPctChange ? `${isPositive ? '+' : ''}${formatNum(quote.percent_change)}%` : '—'})`
                  : 'Delayed / Prev Close'}
              </span>
            </div>
          </div>

          <div className="prism-quote-strip__metrics">
            <div className="prism-metric-item">
              <span className="prism-metric-item__label">Open</span>
              <span className="prism-metric-item__val">{typeof quote.open === 'number' && Number.isFinite(quote.open) ? `${currSymbol}${formatNum(quote.open)}` : '—'}</span>
            </div>
            <div className="prism-metric-item">
              <span className="prism-metric-item__label">Day High</span>
              <span className="prism-metric-item__val">{typeof quote.day_high === 'number' && Number.isFinite(quote.day_high) ? `${currSymbol}${formatNum(quote.day_high)}` : '—'}</span>
            </div>
            <div className="prism-metric-item">
              <span className="prism-metric-item__label">Day Low</span>
              <span className="prism-metric-item__val">{typeof quote.day_low === 'number' && Number.isFinite(quote.day_low) ? `${currSymbol}${formatNum(quote.day_low)}` : '—'}</span>
            </div>
            <div className="prism-metric-item">
              <span className="prism-metric-item__label">Prev Close</span>
              <span className="prism-metric-item__val">{typeof quote.previous_close === 'number' && Number.isFinite(quote.previous_close) ? `${currSymbol}${formatNum(quote.previous_close)}` : '—'}</span>
            </div>
            <div className="prism-metric-item">
              <span className="prism-metric-item__label">Timestamp</span>
              <span className="prism-metric-item__val">{quote.timestamp ? (quote.timestamp.split(' ')[1] || quote.timestamp) : '—'}</span>
            </div>
          </div>
        </div>
      )}

      {errorQuote && (
        <div className="prism-alert prism-alert--error">
          <span>⚠️ {errorQuote}</span>
        </div>
      )}

      {/* Interactive Price Chart */}
      <PriceChart
        symbol={symbol}
        points={historyPoints}
        currency={quote?.currency}
        selectedPeriod={period}
        onSelectPeriod={setPeriod}
        loading={loadingHistory}
        error={errorHistory}
      />

      {/* Phase 2: Deterministic Technical Signals */}
      <TechnicalSignalCard
        signalData={signalData}
        loading={loadingSignal}
        error={errorSignal}
        signalConfig={signalConfig}
        activeGroupId={activeGroupId}
        onApplyConfig={handleApplySignalConfig}
        onAskAI={onAskAI}
      />
    </div>
  )
}
