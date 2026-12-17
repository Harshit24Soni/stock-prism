import React, { useState, useMemo } from 'react'
import type { HistoricalPoint } from '../services/marketApi'

export type Timeframe = '1mo' | '3mo' | '6mo' | '1y'

interface PriceChartProps {
  symbol: string
  points: HistoricalPoint[]
  currency?: string
  selectedPeriod: Timeframe
  onSelectPeriod: (period: Timeframe) => void
  loading?: boolean
  error?: string | null
}

export const PriceChart: React.FC<PriceChartProps> = ({
  symbol,
  points,
  currency = 'INR',
  selectedPeriod,
  onSelectPeriod,
  loading = false,
  error = null,
}) => {
  const [hoverIndex, setHoverIndex] = useState<number | null>(null)

  const currencySymbol = currency.toUpperCase() === 'USD' ? '$' : '₹'

  // Geometry calculations
  const width = 800
  const height = 340
  const padTop = 20
  const padBottom = 40
  const padLeft = 20
  const padRight = 60

  const chartData = useMemo(() => {
    if (!points || points.length === 0) return null

    const validPoints = points.filter(p => typeof p?.close === 'number' && Number.isFinite(p.close))
    if (validPoints.length === 0) return null

    const closes = validPoints.map(p => p.close)
    const minClose = Math.min(...closes)
    const maxClose = Math.max(...closes)
    const range = maxClose - minClose || 1

    const chartW = width - padLeft - padRight
    const chartH = height - padTop - padBottom

    const coords = validPoints.map((p, i) => {
      const x = padLeft + (i / (validPoints.length - 1 || 1)) * chartW
      const y = padTop + chartH - ((p.close - minClose) / range) * chartH
      return { x, y, point: p }
    })

    const pathD = coords.reduce((acc, curr, idx) => {
      return idx === 0 ? `M ${curr.x} ${curr.y}` : `${acc} L ${curr.x} ${curr.y}`
    }, '')

    const first = coords[0]
    const last = coords[coords.length - 1]
    const areaD = `${pathD} L ${last.x} ${height - padBottom} L ${first.x} ${height - padBottom} Z`

    const isPositive = (validPoints[validPoints.length - 1]?.close || 0) >= (validPoints[0]?.close || 0)

    return { coords, pathD, areaD, minClose, maxClose, isPositive }
  }, [points])

  const activePoint = hoverIndex !== null && chartData ? chartData.coords[hoverIndex] : null

  return (
    <div className="prism-chart-card">
      <div className="prism-chart-card__header">
        <div className="prism-chart-card__title-box">
          <span className="prism-chart-card__symbol">{symbol}</span>
          <span className="prism-chart-card__subtitle">Historical Price Action</span>
        </div>

        <div className="prism-timeframe-picker" role="group" aria-label="Select chart timeframe">
          {(['1mo', '3mo', '6mo', '1y'] as Timeframe[]).map(tf => {
            const labelMap: Record<Timeframe, string> = {
              '1mo': '1M',
              '3mo': '3M',
              '6mo': '6M',
              '1y': '1Y',
            }
            return (
              <button
                key={tf}
                className={`prism-timeframe-btn ${selectedPeriod === tf ? 'prism-timeframe-btn--active' : ''}`}
                onClick={() => onSelectPeriod(tf)}
                disabled={loading}
              >
                {labelMap[tf]}
              </button>
            )
          })}
        </div>
      </div>

      <div className="prism-chart-card__canvas-wrapper">
        {loading && (
          <div className="prism-chart-overlay">
            <span className="prism-spinner">Loading chart series...</span>
          </div>
        )}

        {error && (
          <div className="prism-chart-overlay prism-chart-overlay--error">
            <span>⚠️ {error}</span>
          </div>
        )}

        {chartData && !error && (
          <svg
            className="prism-svg-chart"
            viewBox={`0 0 ${width} ${height}`}
            preserveAspectRatio="none"
            onMouseLeave={() => setHoverIndex(null)}
          >
            <defs>
              <linearGradient id={`grad-${symbol}`} x1="0" y1="0" x2="0" y2="1">
                <stop
                  offset="0%"
                  stopColor={chartData.isPositive ? '#10b981' : '#ef4444'}
                  stopOpacity="0.32"
                />
                <stop
                  offset="100%"
                  stopColor={chartData.isPositive ? '#10b981' : '#ef4444'}
                  stopOpacity="0.01"
                />
              </linearGradient>
            </defs>

            {/* Horizontal Grid lines */}
            <line
              x1={padLeft}
              y1={padTop}
              x2={width - padRight}
              y2={padTop}
              className="prism-grid-line"
            />
            <text x={width - padRight + 6} y={padTop + 4} className="prism-grid-label">
              {currencySymbol}{chartData.maxClose.toFixed(2)}
            </text>

            <line
              x1={padLeft}
              y1={height - padBottom}
              x2={width - padRight}
              y2={height - padBottom}
              className="prism-grid-line"
            />
            <text x={width - padRight + 6} y={height - padBottom + 4} className="prism-grid-label">
              {currencySymbol}{chartData.minClose.toFixed(2)}
            </text>

            {/* Area & Line */}
            <path d={chartData.areaD} fill={`url(#grad-${symbol})`} />
            <path
              d={chartData.pathD}
              fill="none"
              stroke={chartData.isPositive ? '#10b981' : '#ef4444'}
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />

            {/* Interactive hover inspection overlay bars */}
            {chartData.coords.map((c, i) => {
              const stepW = (width - padLeft - padRight) / (chartData.coords.length || 1)
              return (
                <rect
                  key={i}
                  x={c.x - stepW / 2}
                  y={0}
                  width={stepW}
                  height={height}
                  fill="transparent"
                  onMouseEnter={() => setHoverIndex(i)}
                  style={{ cursor: 'crosshair' }}
                />
              )
            })}

            {/* Active hover crosshair and marker */}
            {activePoint && (
              <g>
                <line
                  x1={activePoint.x}
                  y1={padTop}
                  x2={activePoint.x}
                  y2={height - padBottom}
                  className="prism-crosshair-line"
                />
                <circle
                  cx={activePoint.x}
                  cy={activePoint.y}
                  r="5"
                  className={chartData.isPositive ? 'prism-point--pos' : 'prism-point--neg'}
                />
              </g>
            )}
          </svg>
        )}

        {/* Hover Tooltip Overlay */}
        {activePoint && (
          <div
            className="prism-chart-tooltip"
            style={{
              left: `${Math.min(activePoint.x, width - 140)}px`,
              top: `${Math.max(activePoint.y - 65, 10)}px`,
            }}
          >
            <div className="prism-chart-tooltip__date">{activePoint.point.date}</div>
            <div className="prism-chart-tooltip__price">
              Close: {currencySymbol}{activePoint.point.close.toFixed(2)}
            </div>
            {activePoint.point.volume > 0 && (
              <div className="prism-chart-tooltip__vol">
                Vol: {activePoint.point.volume.toLocaleString('en-IN')}
              </div>
            )}
          </div>
        )}

        {(!chartData || points.length === 0) && !loading && !error && (
          <div className="prism-chart-overlay">
            <span>No historical price points available for {symbol} ({selectedPeriod}).</span>
          </div>
        )}
      </div>

      <div className="prism-chart-card__footer">
        <span>Provider: Yahoo Finance (Delayed 15m) • Date range: {points[0]?.date || '—'} to {points[points.length - 1]?.date || '—'}</span>
      </div>
    </div>
  )
}

