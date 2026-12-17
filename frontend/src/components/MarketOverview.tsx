import React from 'react'
import type { MarketIndexItem } from '../services/marketApi'

interface MarketOverviewProps {
  indices: MarketIndexItem[]
  marketStatus: 'Open' | 'Closed'
  marketHoursNote: string
  provider: string
  loading?: boolean
  error?: string | null
  onRefresh?: () => void
}

export const MarketOverview: React.FC<MarketOverviewProps> = ({
  indices,
  marketStatus,
  marketHoursNote,
  provider,
  loading = false,
  error = null,
  onRefresh,
}) => {
  return (
    <section className="prism-market-overview">
      <div className="prism-market-overview__header">
        <div>
          <h2 className="prism-section-title">Market Benchmark Overview</h2>
          <p className="prism-section-subtitle">
            Major Indian Indices • Status: <strong className={marketStatus === 'Open' ? 'text-status-open' : 'text-status-closed'}>{marketStatus}</strong> ({marketHoursNote})
          </p>
        </div>
        {onRefresh && (
          <button
            onClick={onRefresh}
            className="prism-btn prism-btn--ghost"
            disabled={loading}
            title="Refresh Market Overview"
          >
            {loading ? 'Refreshing...' : '↻ Refresh'}
          </button>
        )}
      </div>

      {error && (
        <div className="prism-alert prism-alert--warning" role="alert">
          <span>⚠️ {error}</span>
        </div>
      )}

      <div className="prism-market-overview__cards">
        {indices.map(index => {
          const hasChange = typeof index.change === 'number' && Number.isFinite(index.change)
          const hasPct = typeof index.percent_change === 'number' && Number.isFinite(index.percent_change)
          const hasPrice = typeof index.price === 'number' && Number.isFinite(index.price)
          const hasPrevClose = typeof index.previous_close === 'number' && Number.isFinite(index.previous_close)
          const isPositive = (index.change ?? 0) >= 0
          const changeSign = isPositive ? '+' : ''
          const trendIcon = hasChange ? (isPositive ? '▲' : '▼') : '•'

          return (
            <div key={index.symbol} className="prism-index-card">
              <div className="prism-index-card__top">
                <div>
                  <span className="prism-index-card__name">{index.name}</span>
                  <span className="prism-index-card__symbol">{index.symbol} • {index.exchange}</span>
                </div>
                <div
                  className={`prism-pill ${
                    isPositive ? 'prism-pill--positive' : 'prism-pill--negative'
                  }`}
                  aria-label={`${index.name} ${isPositive ? 'up' : 'down'} ${hasPct ? index.percent_change : 0}%`}
                >
                  <span className="prism-pill__icon">{trendIcon}</span>
                  <span className="prism-pill__val">
                    {hasPct ? `${changeSign}${index.percent_change.toFixed(2)}%` : '—'}
                  </span>
                </div>
              </div>

              <div className="prism-index-card__body">
                <span className="prism-index-card__price">
                  {hasPrice ? `₹${index.price.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '—'}
                </span>
                <span
                  className={`prism-index-card__change ${
                    isPositive ? 'text-change-pos' : 'text-change-neg'
                  }`}
                >
                  {hasChange ? `${changeSign}${index.change.toFixed(2)} pts` : '—'}
                </span>
              </div>

              <div className="prism-index-card__footer">
                <span className="prism-index-card__prev">
                  Prev Close: {hasPrevClose ? `₹${index.previous_close.toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : '—'}
                </span>
                <span className="prism-index-card__ts" title={index.timestamp || ''}>
                  {index.timestamp ? (index.timestamp.split(' ')[1] || index.timestamp) : '—'}
                </span>
              </div>
            </div>
          )
        })}

        {indices.length === 0 && !loading && !error && (
          <div className="prism-empty-card">
            <p>No market index metrics currently loaded.</p>
          </div>
        )}
      </div>

      <div className="prism-market-overview__attribution">
        <span>Attribution: {provider}</span>
      </div>
    </section>
  )
}

