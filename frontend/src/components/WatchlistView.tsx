import React, { useState, useEffect } from 'react'
import { watchlistService, type WatchlistItem } from '../services/watchlistService'
import { fetchStockQuote, type StockQuoteResponse } from '../services/marketApi'

interface WatchlistViewProps {
  onSelectStock: (symbol: string) => void
  onNavigateToSearch?: () => void
}

interface WatchlistRowData {
  item: WatchlistItem
  quote?: StockQuoteResponse
  loading: boolean
  error?: string
}

export const WatchlistView: React.FC<WatchlistViewProps> = ({
  onSelectStock,
  onNavigateToSearch,
}) => {
  const [rows, setRows] = useState<WatchlistRowData[]>(() => {
    const list = watchlistService.getWatchlist()
    return list.map(item => ({
      item,
      loading: true,
    }))
  })

  // Initial load quotes asynchronously
  useEffect(() => {
    let ignore = false
    const list = watchlistService.getWatchlist()

    list.forEach((item, index) => {
      fetchStockQuote(item.symbol)
        .then(q => {
          if (!ignore) {
            setRows(prev => {
              const next = [...prev]
              if (next[index]) {
                next[index] = { item, quote: q, loading: false }
              }
              return next
            })
          }
        })
        .catch(err => {
          if (!ignore) {
            setRows(prev => {
              const next = [...prev]
              if (next[index]) {
                next[index] = { item, loading: false, error: err.message || 'Error' }
              }
              return next
            })
          }
        })
    })

    return () => {
      ignore = true
    }
  }, [])

  // Manual refresh handler
  const loadWatchlistData = () => {
    const list = watchlistService.getWatchlist()
    const initialRows: WatchlistRowData[] = list.map(item => ({
      item,
      loading: true,
    }))
    setRows(initialRows)

    list.forEach((item, index) => {
      fetchStockQuote(item.symbol)
        .then(q => {
          setRows(prev => {
            const next = [...prev]
            if (next[index]) {
              next[index] = { item, quote: q, loading: false }
            }
            return next
          })
        })
        .catch(err => {
          setRows(prev => {
            const next = [...prev]
            if (next[index]) {
              next[index] = { item, loading: false, error: err.message || 'Error' }
            }
            return next
          })
        })
    })
  }

  const handleRemove = (e: React.MouseEvent, symbol: string) => {
    e.stopPropagation()
    watchlistService.removeFromWatchlist(symbol)
    setRows(prev => prev.filter(r => r.item.symbol !== symbol))
  }

  return (
    <div className="prism-watchlist-page">
      <div className="prism-watchlist-page__header">
        <div>
          <h2 className="prism-section-title">Personal Watchlist</h2>
          <p className="prism-section-subtitle">
            Track real-time prices and monitor stocks for research ({rows.length} tracked)
          </p>
        </div>
        <button
          className="prism-btn prism-btn--ghost"
          onClick={loadWatchlistData}
          title="Refresh Watchlist Quotes"
        >
          ↻ Refresh Quotes
        </button>
      </div>

      {rows.length > 0 ? (
        <div className="prism-watchlist-table-wrapper">
          <table className="prism-watchlist-table" aria-label="Personal Stock Watchlist">
            <thead>
              <tr>
                <th>Symbol & Company</th>
                <th>Exchange</th>
                <th style={{ textAlign: 'right' }}>Current Price</th>
                <th style={{ textAlign: 'right' }}>24h Change</th>
                <th style={{ textAlign: 'center' }}>Action</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ item, quote, loading, error }) => {
                const isPositive = (quote?.change || 0) >= 0
                const currSign = quote?.currency === 'USD' ? '$' : '₹'

                return (
                  <tr
                    key={item.symbol}
                    className="prism-watchlist-row"
                    onClick={() => onSelectStock(item.symbol)}
                    tabIndex={0}
                    role="button"
                    onKeyDown={e => e.key === 'Enter' && onSelectStock(item.symbol)}
                  >
                    <td>
                      <div className="prism-watchlist-symbol-cell">
                        <span className="prism-symbol-bold">{item.symbol}</span>
                        <span className="prism-company-sub">{quote?.name || item.name}</span>
                      </div>
                    </td>
                    <td>
                      <span className="prism-badge prism-badge--exchange">{quote?.exchange || item.exchange || 'NSE'}</span>
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      {loading ? (
                        <span className="prism-text-dim">Loading...</span>
                      ) : error ? (
                        <span className="prism-text-dim" title={error}>Unavailable</span>
                      ) : (
                        <span className="prism-price-val">
                          {typeof quote?.price === 'number' && Number.isFinite(quote.price)
                            ? `${currSign}${quote.price.toFixed(2)}`
                            : typeof quote?.previous_close === 'number' && Number.isFinite(quote.previous_close)
                            ? `${currSign}${quote.previous_close.toFixed(2)}`
                            : '—'}
                        </span>
                      )}
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      {loading ? (
                        <span className="prism-text-dim">—</span>
                      ) : quote && typeof quote.percent_change === 'number' && Number.isFinite(quote.percent_change) ? (
                        <span
                          className={`prism-pill ${
                            isPositive ? 'prism-pill--positive' : 'prism-pill--negative'
                          }`}
                        >
                          {isPositive ? '▲ +' : '▼ '}{quote.percent_change.toFixed(2)}%
                        </span>
                      ) : (
                        <span className="prism-text-dim">—</span>
                      )}
                    </td>
                    <td style={{ textAlign: 'center' }}>
                      <button
                        className="prism-remove-btn"
                        onClick={e => handleRemove(e, item.symbol)}
                        title={`Remove ${item.symbol} from watchlist`}
                        aria-label={`Remove ${item.symbol} from watchlist`}
                      >
                        ✕
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="prism-empty-watchlist">
          <div className="prism-empty-icon">★</div>
          <h3>Your Watchlist is Empty</h3>
          <p>
            Track equities from the National Stock Exchange (NSE), Bombay Stock Exchange (BSE), and US Markets.
          </p>
          {onNavigateToSearch && (
            <button className="prism-btn prism-btn--primary" onClick={onNavigateToSearch}>
              Search Stocks to Add
            </button>
          )}
        </div>
      )}
    </div>
  )
}

