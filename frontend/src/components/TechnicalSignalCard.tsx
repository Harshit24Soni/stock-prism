import React, { useState } from 'react'
import type { TechnicalSignalResponse } from '../services/marketApi'

interface TechnicalSignalCardProps {
  signalData: TechnicalSignalResponse | null
  loading: boolean
  error: string | null
  onAskAI?: (promptText: string) => void
}

export const TechnicalSignalCard: React.FC<TechnicalSignalCardProps> = ({
  signalData,
  loading,
  error,
  onAskAI,
}) => {
  const [showFullRules, setShowFullRules] = useState(false)

  if (loading) {
    return (
      <div className="prism-signal-card prism-signal-card--loading">
        <div className="prism-signal-loading-indicator">
          <span className="prism-spinner">⏳</span>
          <span>Computing deterministic technical signals (SMA, EMA, RSI, MACD, ATR, Volume)...</span>
        </div>
      </div>
    )
  }

  if (error || !signalData) {
    return (
      <div className="prism-signal-card prism-signal-card--error">
        <div className="prism-signal-card__header">
          <span className="prism-section-title">Deterministic Technical Analysis</span>
          <span className="prism-badge prism-badge--neutral">Signal Unavailable</span>
        </div>
        <p className="prism-text-dim">
          {error || 'Unable to compute technical signals. Please check historical data sufficiency.'}
        </p>
      </div>
    )
  }

  const {
    ticker,
    company_name,
    signal,
    signal_type,
    strategy_version,
    market_data_timestamp,
    indicators,
    satisfied_rules,
    unsatisfied_rules,
    supporting_evidence,
    counterarguments,
    risks,
    invalidation_conditions,
    data_quality,
    disclaimer,
  } = signalData

  const getSignalBadgeClass = () => {
    switch (signal) {
      case 'BUY_CANDIDATE':
        return 'prism-signal-badge prism-signal-badge--buy'
      case 'SELL_CANDIDATE':
        return 'prism-signal-badge prism-signal-badge--sell'
      case 'HOLD':
        return 'prism-signal-badge prism-signal-badge--hold'
      case 'AVOID':
        return 'prism-signal-badge prism-signal-badge--avoid'
      default:
        return 'prism-signal-badge prism-signal-badge--unavailable'
    }
  }

  const formatSignalLabel = () => {
    switch (signal) {
      case 'BUY_CANDIDATE':
        return 'BUY CANDIDATE'
      case 'SELL_CANDIDATE':
        return 'SELL CANDIDATE'
      case 'HOLD':
        return 'HOLD'
      case 'AVOID':
        return 'AVOID'
      default:
        return 'UNAVAILABLE'
    }
  }

  const handleExplainAI = () => {
    if (onAskAI) {
      onAskAI(
        `Explain the technical setup for ${company_name} (${ticker}). The engine calculated a ${signal} signal (${signal_type}) with RSI at ${indicators.rsi_14 ?? 'N/A'}, MACD histogram at ${indicators.macd_histogram ?? 'N/A'}, and price at ${indicators.current_price}. Explain the evidence and key invalidation levels.`
      )
    }
  }

  return (
    <div className="prism-signal-card">
      {/* Header Banner */}
      <div className="prism-signal-card__header">
        <div>
          <div className="prism-signal-meta-row">
            <span className="prism-signal-category-tag">{signal_type.replace(/_/g, ' ')}</span>
            <span className="prism-signal-version-tag">Strategy v{strategy_version}</span>
            <span className="prism-signal-timestamp-tag">Data: {market_data_timestamp}</span>
          </div>
          <h2 className="prism-signal-title">Technical Signal & Setup</h2>
        </div>

        <div className="prism-signal-badge-container">
          <span className={getSignalBadgeClass()}>{formatSignalLabel()}</span>
        </div>
      </div>

      {/* Primary Indicator Metrics Grid */}
      <div className="prism-signal-indicators-grid">
        {/* Moving Averages */}
        <div className="prism-signal-metric-tile">
          <span className="prism-signal-metric-tile__title">Moving Averages</span>
          <div className="prism-signal-metric-tile__rows">
            <div className="prism-signal-metric-subrow">
              <span className="prism-text-dim">20 EMA:</span>
              <span className="prism-bold-val">{indicators.ema_20?.toFixed(2) ?? '—'}</span>
            </div>
            <div className="prism-signal-metric-subrow">
              <span className="prism-text-dim">50 SMA:</span>
              <span className="prism-bold-val">{indicators.sma_50?.toFixed(2) ?? '—'}</span>
            </div>
            <div className="prism-signal-metric-subrow">
              <span className="prism-text-dim">200 SMA:</span>
              <span className="prism-bold-val">
                {indicators.sma_200 ? indicators.sma_200.toFixed(2) : 'N/A (<200 bars)'}
              </span>
            </div>
          </div>
        </div>

        {/* RSI 14 */}
        <div className="prism-signal-metric-tile">
          <span className="prism-signal-metric-tile__title">RSI (14-Period)</span>
          <div className="prism-signal-metric-main">
            <span className="prism-signal-metric-hero-val">{indicators.rsi_14?.toFixed(1) ?? '—'}</span>
            <span
              className={`prism-signal-metric-subbadge ${
                indicators.rsi_14 && indicators.rsi_14 > 70
                  ? 'prism-subbadge--warning'
                  : indicators.rsi_14 && indicators.rsi_14 < 30
                  ? 'prism-subbadge--info'
                  : 'prism-subbadge--positive'
              }`}
            >
              {indicators.rsi_14 && indicators.rsi_14 > 70
                ? 'Overbought (>70)'
                : indicators.rsi_14 && indicators.rsi_14 < 30
                ? 'Oversold (<30)'
                : 'Constructive (40-70)'}
            </span>
          </div>
          <span className="prism-text-dim prism-text-micro">Wilder's Smoothed Momentum</span>
        </div>

        {/* MACD */}
        <div className="prism-signal-metric-tile">
          <span className="prism-signal-metric-tile__title">MACD (12, 26, 9)</span>
          <div className="prism-signal-metric-tile__rows">
            <div className="prism-signal-metric-subrow">
              <span className="prism-text-dim">MACD Line:</span>
              <span className="prism-bold-val">{indicators.macd?.toFixed(2) ?? '—'}</span>
            </div>
            <div className="prism-signal-metric-subrow">
              <span className="prism-text-dim">Signal Line:</span>
              <span className="prism-bold-val">{indicators.macd_signal?.toFixed(2) ?? '—'}</span>
            </div>
            <div className="prism-signal-metric-subrow">
              <span className="prism-text-dim">Histogram:</span>
              <span
                className={`prism-bold-val ${
                  (indicators.macd_histogram ?? 0) >= 0 ? 'text-change-pos' : 'text-change-neg'
                }`}
              >
                {indicators.macd_histogram && indicators.macd_histogram >= 0 ? '+' : ''}
                {indicators.macd_histogram?.toFixed(2) ?? '—'}
              </span>
            </div>
          </div>
        </div>

        {/* Volume Dynamics */}
        <div className="prism-signal-metric-tile">
          <span className="prism-signal-metric-tile__title">Volume Dynamics</span>
          <div className="prism-signal-metric-main">
            <span className="prism-signal-metric-hero-val">
              {indicators.volume_ratio ? `${indicators.volume_ratio.toFixed(2)}x` : '—'}
            </span>
            <span
              className={`prism-signal-metric-subbadge ${
                indicators.volume_ratio && indicators.volume_ratio >= 1.0
                  ? 'prism-subbadge--positive'
                  : 'prism-subbadge--neutral'
              }`}
            >
              {indicators.volume_ratio && indicators.volume_ratio >= 1.0
                ? 'Above 20d Average'
                : 'Below 20d Average'}
            </span>
          </div>
          <span className="prism-text-dim prism-text-micro">
            20-Day Avg: {indicators.volume_sma_20 ? indicators.volume_sma_20.toLocaleString() : '—'}
          </span>
        </div>

        {/* Volatility - ATR 14 */}
        <div className="prism-signal-metric-tile">
          <span className="prism-signal-metric-tile__title">Volatility (ATR 14)</span>
          <div className="prism-signal-metric-tile__rows">
            <div className="prism-signal-metric-subrow">
              <span className="prism-text-dim">Daily True Range:</span>
              <span className="prism-bold-val">±{indicators.atr_14?.toFixed(2) ?? '—'}</span>
            </div>
            <div className="prism-signal-metric-subrow">
              <span className="prism-text-dim">ATR / Price Ratio:</span>
              <span className="prism-bold-val">
                {indicators.atr_14 && indicators.current_price > 0
                  ? `${((indicators.atr_14 / indicators.current_price) * 100).toFixed(1)}%`
                  : '—'}
              </span>
            </div>
            <div className="prism-signal-metric-subrow">
              <span className="prism-text-dim">Valid Sample:</span>
              <span className="prism-bold-val">{data_quality.valid_bars} bars</span>
            </div>
          </div>
        </div>
      </div>

      {/* Structured Evidence & Risk Analysis */}
      <div className="prism-signal-breakdown-grid">
        {/* Supporting Evidence */}
        <div className="prism-signal-evidence-card">
          <h3 className="prism-signal-section-heading">
            <span className="prism-indicator-bullet prism-bullet--green">●</span>
            Supporting Evidence ({supporting_evidence.length})
          </h3>
          <ul className="prism-signal-list">
            {supporting_evidence.map((ev, i) => (
              <li key={i}>{ev}</li>
            ))}
          </ul>
        </div>

        {/* Counterarguments & Risks */}
        <div className="prism-signal-evidence-card">
          <h3 className="prism-signal-section-heading">
            <span className="prism-indicator-bullet prism-bullet--amber">●</span>
            Risks & Counterarguments ({risks.length + counterarguments.length})
          </h3>
          <ul className="prism-signal-list">
            {risks.map((rk, i) => (
              <li key={`r-${i}`}>{rk}</li>
            ))}
            {counterarguments.map((ca, i) => (
              <li key={`ca-${i}`} className="prism-text-dim">{ca}</li>
            ))}
          </ul>
        </div>
      </div>

      {/* Invalidation Conditions (Stop/Exit criteria) */}
      {invalidation_conditions.length > 0 && (
        <div className="prism-signal-invalidation-box">
          <h3 className="prism-signal-section-heading">
            <span className="prism-indicator-bullet prism-bullet--red">■</span>
            Setup Invalidation Conditions
          </h3>
          <ul className="prism-signal-list prism-signal-list--invalidation">
            {invalidation_conditions.map((inv, i) => (
              <li key={i}>{inv}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Data Quality Warnings if any */}
      {data_quality.warnings.length > 0 && (
        <div className="prism-signal-quality-note">
          <span className="prism-signal-quality-title">Data Quality Notes:</span>
          {data_quality.warnings.map((w, i) => (
            <span key={i} className="prism-signal-quality-item">• {w}</span>
          ))}
        </div>
      )}

      {/* Strategy Rule Checklist Toggle */}
      <div className="prism-signal-toggle-row">
        <button
          className="prism-btn prism-btn--ghost"
          onClick={() => setShowFullRules(!showFullRules)}
        >
          {showFullRules ? '▲ Hide Strategy Rule Checklist' : '▼ View Strategy Rule Checklist'}
        </button>

        {onAskAI && (
          <button className="prism-btn prism-btn--secondary" onClick={handleExplainAI}>
            💬 Ask AI to Explain This Signal
          </button>
        )}
      </div>

      {showFullRules && (
        <div className="prism-signal-rules-panel">
          <div className="prism-signal-rules-col">
            <h4 className="prism-signal-rules-heading">Satisfied Rules ({satisfied_rules.length})</h4>
            <div className="prism-rules-tags">
              {satisfied_rules.map((rule, idx) => (
                <span key={idx} className="prism-rule-tag prism-rule-tag--satisfied">
                  ✓ {rule}
                </span>
              ))}
            </div>
          </div>

          <div className="prism-signal-rules-col">
            <h4 className="prism-signal-rules-heading">Unsatisfied Rules ({unsatisfied_rules.length})</h4>
            <div className="prism-rules-tags">
              {unsatisfied_rules.length > 0 ? (
                unsatisfied_rules.map((rule, idx) => (
                  <span key={idx} className="prism-rule-tag prism-rule-tag--unsatisfied">
                    ✕ {rule}
                  </span>
                ))
              ) : (
                <span className="prism-text-dim prism-text-micro">None (All primary conditions met)</span>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Mandatory Disclaimer */}
      <div className="prism-signal-disclaimer">
        <span>ℹ️ {disclaimer}</span>
      </div>
    </div>
  )
}

