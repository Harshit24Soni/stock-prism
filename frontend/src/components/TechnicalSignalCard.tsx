import React, { useState, useEffect } from 'react'
import {
  DEFAULT_SIGNAL_CONFIG,
  type SignalConfig,
  type TechnicalSignalResponse,
} from '../services/marketApi'
import { signalGroupService, type SignalGroup } from '../services/signalGroupService'

interface TechnicalSignalCardProps {
  signalData: TechnicalSignalResponse | null
  loading: boolean
  error: string | null
  signalConfig?: SignalConfig
  activeGroupId?: string | null
  onApplyConfig?: (config: SignalConfig, groupId: string | null) => void
  onAskAI?: (promptText: string) => void
}

type SignalToggleKey =
  | 'use_ema_short'
  | 'use_sma_medium'
  | 'use_sma_long'
  | 'use_rsi'
  | 'use_macd'
  | 'use_volume'
  | 'use_atr'

const SIGNAL_ITEMS: { key: SignalToggleKey; label: string; hint: string }[] = [
  { key: 'use_ema_short', label: 'Short EMA', hint: 'Short-term trend support' },
  { key: 'use_sma_medium', label: 'Medium SMA', hint: 'Intermediate trend' },
  { key: 'use_sma_long', label: 'Long SMA', hint: 'Macro trend & Cross' },
  { key: 'use_rsi', label: 'RSI Momentum', hint: 'Oversold / Overbought bands' },
  { key: 'use_macd', label: 'MACD', hint: 'Trend momentum crossover' },
  { key: 'use_volume', label: 'Volume', hint: 'Participation ratio vs avg' },
  { key: 'use_atr', label: 'ATR Volatility', hint: 'Daily true range / price cap' },
]

function validateSignalConfig(cfg: SignalConfig): string | null {
  const anyOn =
    cfg.use_ema_short ||
    cfg.use_sma_medium ||
    cfg.use_sma_long ||
    cfg.use_rsi ||
    cfg.use_macd ||
    cfg.use_volume ||
    cfg.use_atr
  if (!anyOn) {
    return 'Select at least one technical signal to evaluate.'
  }
  if (cfg.macd_fast >= cfg.macd_slow) {
    return 'MACD Fast period must be strictly smaller than MACD Slow period.'
  }
  if (cfg.rsi_oversold > cfg.rsi_constructive_min) {
    return 'RSI Oversold threshold must be <= Constructive Minimum.'
  }
  if (cfg.rsi_constructive_min >= cfg.rsi_overbought) {
    return 'RSI Constructive Minimum must be strictly less than Overbought threshold.'
  }
  return null
}

export const TechnicalSignalCard: React.FC<TechnicalSignalCardProps> = ({
  signalData,
  loading,
  error,
  signalConfig = DEFAULT_SIGNAL_CONFIG,
  activeGroupId = null,
  onApplyConfig,
  onAskAI,
}) => {
  const [showFullRules, setShowFullRules] = useState(false)
  const [showCustomizer, setShowCustomizer] = useState(false)
  const [groups, setGroups] = useState<SignalGroup[]>(() => signalGroupService.getAllGroups())
  const [draftConfig, setDraftConfig] = useState<SignalConfig>(signalConfig)
  const [newGroupName, setNewGroupName] = useState('')
  const [configError, setConfigError] = useState<string | null>(null)
  const [groupNotice, setGroupNotice] = useState<string | null>(null)

  useEffect(() => {
    setDraftConfig(signalConfig)
  }, [signalConfig])

  const activeGroup = groups.find(g => g.id === activeGroupId) || null
  const isCustomGroupModified =
    activeGroup !== null && !signalGroupService.configsEqual(activeGroup.config, signalConfig)
  const isDefaultActive = signalGroupService.configsEqual(signalConfig, DEFAULT_SIGNAL_CONFIG)

  const handleSelectGroup = (group: SignalGroup) => {
    setConfigError(null)
    setGroupNotice(`Applied group "${group.name}"`)
    setDraftConfig(group.config)
    onApplyConfig?.(group.config, group.id)
  }

  const handleDeleteGroup = (e: React.MouseEvent, group: SignalGroup) => {
    e.stopPropagation()
    const updated = signalGroupService.deleteGroup(group.id)
    setGroups(updated)
    setGroupNotice(`Deleted group "${group.name}"`)
    if (activeGroupId === group.id) {
      onApplyConfig?.(signalConfig, null)
    }
  }

  const handleToggleSignal = (key: SignalToggleKey) => {
    setConfigError(null)
    setDraftConfig(prev => ({ ...prev, [key]: !prev[key] }))
  }

  const handleSelectAllSignals = (enabled: boolean) => {
    setConfigError(null)
    setDraftConfig(prev => ({
      ...prev,
      use_ema_short: enabled,
      use_sma_medium: enabled,
      use_sma_long: enabled,
      use_rsi: enabled,
      use_macd: enabled,
      use_volume: enabled,
      use_atr: enabled,
    }))
  }

  const handleApplyDraft = () => {
    const err = validateSignalConfig(draftConfig)
    if (err) {
      setConfigError(err)
      return
    }
    setConfigError(null)
    const matchingGroup = groups.find(g => signalGroupService.configsEqual(g.config, draftConfig))
    setGroupNotice(matchingGroup ? `Matched group "${matchingGroup.name}"` : 'Applied custom signal configuration')
    onApplyConfig?.(draftConfig, matchingGroup ? matchingGroup.id : null)
  }

  const handleSaveGroup = () => {
    const trimmedName = newGroupName.trim()
    if (!trimmedName) {
      setConfigError('Enter a name for the signal group before saving.')
      return
    }
    const err = validateSignalConfig(draftConfig)
    if (err) {
      setConfigError(err)
      return
    }
    setConfigError(null)
    const created = signalGroupService.createGroup(trimmedName, draftConfig)
    setGroups(signalGroupService.getAllGroups())
    setNewGroupName('')
    setGroupNotice(`Saved and activated group "${created.name}"`)
    onApplyConfig?.(created.config, created.id)
  }

  const handleUpdateSelectedGroup = () => {
    if (!activeGroup || activeGroup.isBuiltIn) return
    const err = validateSignalConfig(draftConfig)
    if (err) {
      setConfigError(err)
      return
    }
    setConfigError(null)
    const updated = signalGroupService.updateGroup(activeGroup.id, draftConfig)
    setGroups(updated)
    setGroupNotice(`Updated group "${activeGroup.name}"`)
    onApplyConfig?.(draftConfig, activeGroup.id)
  }

  const handleResetDefaults = () => {
    const balanced = { ...DEFAULT_SIGNAL_CONFIG }
    setDraftConfig(balanced)
    setConfigError(null)
    setGroupNotice('Reset to Default Balanced signals')
    onApplyConfig?.(balanced, 'builtin-balanced')
  }

  const renderGroupAndCustomizerControls = () => (
    <div className="prism-signal-controls-shell">
      {/* Saved Signal Groups Quick Bar */}
      <div className="prism-signal-groups-bar">
        <div className="prism-signal-groups-label-row">
          <span className="prism-signal-groups-label">Signal Groups:</span>
          {activeGroup && isCustomGroupModified && (
            <span className="prism-signal-modified-pill">Modified from {activeGroup.name}</span>
          )}
          {groupNotice && <span className="prism-signal-notice-pill">{groupNotice}</span>}
        </div>

        <div className="prism-signal-groups-pills">
          {groups.map(group => {
            const isSelected = activeGroupId === group.id
            return (
              <button
                key={group.id}
                type="button"
                className={`prism-group-pill ${isSelected ? 'prism-group-pill--active' : ''}`}
                title={group.description || group.name}
                onClick={() => handleSelectGroup(group)}
              >
                <span>{group.name}</span>
                {!group.isBuiltIn && (
                  <span
                    role="button"
                    aria-label={`Delete ${group.name}`}
                    className="prism-group-pill__delete"
                    onClick={e => handleDeleteGroup(e, group)}
                  >
                    ×
                  </span>
                )}
              </button>
            )
          })}

          {onApplyConfig && (
            <button
              type="button"
              className={`prism-btn prism-btn--ghost prism-customize-btn ${showCustomizer ? 'prism-customize-btn--open' : ''}`}
              onClick={() => setShowCustomizer(!showCustomizer)}
            >
              {showCustomizer ? '▲ Close Signal Studio' : '⚙ Customize Signals & Groups'}
            </button>
          )}
        </div>
      </div>

      {/* Collapsible Signal Customizer & Group Builder */}
      {showCustomizer && onApplyConfig && (
        <div className="prism-signal-customizer">
          <div className="prism-customizer-section">
            <div className="prism-customizer-section__header">
              <div>
                <h3 className="prism-customizer-title">1. Select Technical Signals</h3>
                <p className="prism-text-dim prism-text-micro">
                  Summary, rules, and BUY / SELL / HOLD / AVOID are recalculated strictly from selected signals.
                </p>
              </div>
              <div className="prism-customizer-quick-actions">
                <button type="button" className="prism-mini-link" onClick={() => handleSelectAllSignals(true)}>
                  Select All
                </button>
                <button type="button" className="prism-mini-link" onClick={() => handleSelectAllSignals(false)}>
                  Clear All
                </button>
              </div>
            </div>

            <div className="prism-signal-toggles-grid">
              {SIGNAL_ITEMS.map(item => {
                const active = draftConfig[item.key]
                return (
                  <label
                    key={item.key}
                    className={`prism-signal-toggle-chip ${active ? 'prism-signal-toggle-chip--active' : ''}`}
                  >
                    <input
                      type="checkbox"
                      checked={active}
                      onChange={() => handleToggleSignal(item.key)}
                    />
                    <div className="prism-signal-toggle-chip__text">
                      <span className="prism-signal-toggle-chip__label">{item.label}</span>
                      <span className="prism-signal-toggle-chip__hint">{item.hint}</span>
                    </div>
                  </label>
                )
              })}
            </div>
          </div>

          <div className="prism-customizer-section">
            <h3 className="prism-customizer-title">2. Adjust Signal Periods & Thresholds</h3>
            <div className="prism-params-grid">
              {draftConfig.use_ema_short && (
                <div className="prism-param-card">
                  <span className="prism-param-card__title">Short EMA</span>
                  <label className="prism-param-field">
                    <span>Period (bars)</span>
                    <input
                      type="number"
                      min={2}
                      max={200}
                      value={draftConfig.ema_short_period}
                      onChange={e =>
                        setDraftConfig(p => ({ ...p, ema_short_period: Math.max(2, Number(e.target.value) || 2) }))
                      }
                    />
                  </label>
                </div>
              )}

              {draftConfig.use_sma_medium && (
                <div className="prism-param-card">
                  <span className="prism-param-card__title">Medium SMA</span>
                  <label className="prism-param-field">
                    <span>Period (bars)</span>
                    <input
                      type="number"
                      min={5}
                      max={300}
                      value={draftConfig.sma_medium_period}
                      onChange={e =>
                        setDraftConfig(p => ({ ...p, sma_medium_period: Math.max(5, Number(e.target.value) || 5) }))
                      }
                    />
                  </label>
                </div>
              )}

              {draftConfig.use_sma_long && (
                <div className="prism-param-card">
                  <span className="prism-param-card__title">Long SMA</span>
                  <label className="prism-param-field">
                    <span>Period (bars)</span>
                    <input
                      type="number"
                      min={10}
                      max={500}
                      value={draftConfig.sma_long_period}
                      onChange={e =>
                        setDraftConfig(p => ({ ...p, sma_long_period: Math.max(10, Number(e.target.value) || 10) }))
                      }
                    />
                  </label>
                </div>
              )}

              {draftConfig.use_rsi && (
                <div className="prism-param-card prism-param-card--wide">
                  <span className="prism-param-card__title">RSI Momentum</span>
                  <div className="prism-param-row">
                    <label className="prism-param-field">
                      <span>Period</span>
                      <input
                        type="number"
                        min={2}
                        max={100}
                        value={draftConfig.rsi_period}
                        onChange={e =>
                          setDraftConfig(p => ({ ...p, rsi_period: Math.max(2, Number(e.target.value) || 2) }))
                        }
                      />
                    </label>
                    <label className="prism-param-field">
                      <span>Oversold (&lt;)</span>
                      <input
                        type="number"
                        min={5}
                        max={50}
                        value={draftConfig.rsi_oversold}
                        onChange={e =>
                          setDraftConfig(p => ({ ...p, rsi_oversold: Number(e.target.value) || 30 }))
                        }
                      />
                    </label>
                    <label className="prism-param-field">
                      <span>Bullish Min</span>
                      <input
                        type="number"
                        min={10}
                        max={65}
                        value={draftConfig.rsi_constructive_min}
                        onChange={e =>
                          setDraftConfig(p => ({ ...p, rsi_constructive_min: Number(e.target.value) || 40 }))
                        }
                      />
                    </label>
                    <label className="prism-param-field">
                      <span>Overbought (&gt;)</span>
                      <input
                        type="number"
                        min={50}
                        max={95}
                        value={draftConfig.rsi_overbought}
                        onChange={e =>
                          setDraftConfig(p => ({ ...p, rsi_overbought: Number(e.target.value) || 70 }))
                        }
                      />
                    </label>
                  </div>
                </div>
              )}

              {draftConfig.use_macd && (
                <div className="prism-param-card prism-param-card--wide">
                  <span className="prism-param-card__title">MACD</span>
                  <div className="prism-param-row">
                    <label className="prism-param-field">
                      <span>Fast</span>
                      <input
                        type="number"
                        min={2}
                        max={100}
                        value={draftConfig.macd_fast}
                        onChange={e =>
                          setDraftConfig(p => ({ ...p, macd_fast: Math.max(2, Number(e.target.value) || 2) }))
                        }
                      />
                    </label>
                    <label className="prism-param-field">
                      <span>Slow</span>
                      <input
                        type="number"
                        min={5}
                        max={200}
                        value={draftConfig.macd_slow}
                        onChange={e =>
                          setDraftConfig(p => ({ ...p, macd_slow: Math.max(5, Number(e.target.value) || 5) }))
                        }
                      />
                    </label>
                    <label className="prism-param-field">
                      <span>Signal</span>
                      <input
                        type="number"
                        min={2}
                        max={50}
                        value={draftConfig.macd_signal}
                        onChange={e =>
                          setDraftConfig(p => ({ ...p, macd_signal: Math.max(2, Number(e.target.value) || 2) }))
                        }
                      />
                    </label>
                  </div>
                </div>
              )}

              {draftConfig.use_volume && (
                <div className="prism-param-card prism-param-card--wide">
                  <span className="prism-param-card__title">Volume Filter</span>
                  <div className="prism-param-row">
                    <label className="prism-param-field">
                      <span>Avg Period</span>
                      <input
                        type="number"
                        min={2}
                        max={200}
                        value={draftConfig.volume_period}
                        onChange={e =>
                          setDraftConfig(p => ({ ...p, volume_period: Math.max(2, Number(e.target.value) || 2) }))
                        }
                      />
                    </label>
                    <label className="prism-param-field">
                      <span>Min Ratio (x)</span>
                      <input
                        type="number"
                        min={0.1}
                        max={10}
                        step={0.1}
                        value={draftConfig.volume_min_ratio}
                        onChange={e =>
                          setDraftConfig(p => ({ ...p, volume_min_ratio: Number(e.target.value) || 1.0 }))
                        }
                      />
                    </label>
                  </div>
                  <label className="prism-param-checkbox">
                    <input
                      type="checkbox"
                      checked={draftConfig.volume_require_confirmation}
                      onChange={e =>
                        setDraftConfig(p => ({ ...p, volume_require_confirmation: e.target.checked }))
                      }
                    />
                    <span>Require Volume &gt;= Min Ratio for BUY</span>
                  </label>
                </div>
              )}

              {draftConfig.use_atr && (
                <div className="prism-param-card prism-param-card--wide">
                  <span className="prism-param-card__title">ATR Volatility</span>
                  <div className="prism-param-row">
                    <label className="prism-param-field">
                      <span>Period</span>
                      <input
                        type="number"
                        min={2}
                        max={100}
                        value={draftConfig.atr_period}
                        onChange={e =>
                          setDraftConfig(p => ({ ...p, atr_period: Math.max(2, Number(e.target.value) || 2) }))
                        }
                      />
                    </label>
                    <label className="prism-param-field">
                      <span>Max ATR/Price (%)</span>
                      <input
                        type="number"
                        min={0.5}
                        max={50}
                        step={0.5}
                        value={Number((draftConfig.atr_max_volatility_ratio * 100).toFixed(1))}
                        onChange={e => {
                          const pct = Number(e.target.value) || 5
                          setDraftConfig(p => ({ ...p, atr_max_volatility_ratio: Math.min(0.5, Math.max(0.005, pct / 100)) }))
                        }}
                      />
                    </label>
                  </div>
                  <label className="prism-param-checkbox">
                    <input
                      type="checkbox"
                      checked={draftConfig.atr_avoid_high_volatility}
                      onChange={e =>
                        setDraftConfig(p => ({ ...p, atr_avoid_high_volatility: e.target.checked }))
                      }
                    />
                    <span>Set signal to AVOID when volatility exceeds cap</span>
                  </label>
                </div>
              )}
            </div>
          </div>

          {configError && (
            <div className="prism-customizer-error">⚠️ {configError}</div>
          )}

          {/* Save as Group & Apply Actions */}
          <div className="prism-customizer-footer">
            <div className="prism-customizer-save-group">
              <input
                type="text"
                className="prism-group-name-input"
                placeholder='Save selected signals as group (e.g. "Swing Setup")'
                value={newGroupName}
                onChange={e => setNewGroupName(e.target.value)}
                onKeyDown={e => {
                  if (e.key === 'Enter') handleSaveGroup()
                }}
              />
              <button type="button" className="prism-btn prism-btn--secondary" onClick={handleSaveGroup}>
                + Save Group
              </button>
              {activeGroup && !activeGroup.isBuiltIn && (
                <button type="button" className="prism-btn prism-btn--ghost" onClick={handleUpdateSelectedGroup}>
                  Update "{activeGroup.name}"
                </button>
              )}
            </div>

            <div className="prism-customizer-apply-actions">
              <button type="button" className="prism-btn prism-btn--ghost" onClick={handleResetDefaults}>
                Reset Defaults
              </button>
              <button type="button" className="prism-btn prism-btn--primary" onClick={handleApplyDraft}>
                Apply & Recalculate
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )

  if (loading) {
    return (
      <div className="prism-signal-card prism-signal-card--loading">
        {renderGroupAndCustomizerControls()}
        <div className="prism-signal-loading-indicator">
          <span className="prism-spinner">⏳</span>
          <span>Computing deterministic technical signals for your selected configuration...</span>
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
        {renderGroupAndCustomizerControls()}
        <p className="prism-text-dim">
          {error || 'Unable to compute technical signals. Please check historical data sufficiency.'}
        </p>
        {!isDefaultActive && onApplyConfig && (
          <div>
            <button type="button" className="prism-btn prism-btn--ghost" onClick={handleResetDefaults}>
              Reset to Default Signals
            </button>
          </div>
        )}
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
    applied_config,
    active_signals,
    disclaimer,
  } = signalData

  const effectiveCfg = applied_config || signalConfig
  const showMaTile =
    effectiveCfg.use_ema_short || effectiveCfg.use_sma_medium || effectiveCfg.use_sma_long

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
      const activeList =
        active_signals && active_signals.length > 0 ? active_signals.join(', ') : 'standard indicators'
      const rsiText = effectiveCfg.use_rsi ? `RSI(${effectiveCfg.rsi_period})=${indicators.rsi_14 ?? 'N/A'}` : 'RSI=disabled'
      const macdText = effectiveCfg.use_macd
        ? `MACD hist=${indicators.macd_histogram ?? 'N/A'}`
        : 'MACD=disabled'
      onAskAI(
        `Explain the technical setup for ${company_name} (${ticker}) using active signals [${activeList}]. The engine calculated a ${signal} signal (${signal_type}) with ${rsiText}, ${macdText}, and price at ${indicators.current_price}. Explain the evidence and key invalidation levels.`
      )
    }
  }

  const rsiVal = indicators.rsi_14
  const atrMaxPct = (effectiveCfg.atr_max_volatility_ratio * 100).toFixed(1)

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

      {/* Signal Groups & Customizer */}
      {renderGroupAndCustomizerControls()}

      {/* Active Signals Strip */}
      {active_signals && active_signals.length > 0 && (
        <div className="prism-active-signals-strip">
          <span className="prism-text-dim prism-text-micro">Active in evaluation:</span>
          {active_signals.map((lbl, idx) => (
            <span key={idx} className="prism-active-signal-chip">
              {lbl}
            </span>
          ))}
        </div>
      )}

      {/* Primary Indicator Metrics Grid (only enabled indicators) */}
      <div className="prism-signal-indicators-grid">
        {showMaTile && (
          <div className="prism-signal-metric-tile">
            <span className="prism-signal-metric-tile__title">Moving Averages</span>
            <div className="prism-signal-metric-tile__rows">
              {effectiveCfg.use_ema_short && (
                <div className="prism-signal-metric-subrow">
                  <span className="prism-text-dim">{effectiveCfg.ema_short_period} EMA:</span>
                  <span className="prism-bold-val">{indicators.ema_20?.toFixed(2) ?? '—'}</span>
                </div>
              )}
              {effectiveCfg.use_sma_medium && (
                <div className="prism-signal-metric-subrow">
                  <span className="prism-text-dim">{effectiveCfg.sma_medium_period} SMA:</span>
                  <span className="prism-bold-val">{indicators.sma_50?.toFixed(2) ?? '—'}</span>
                </div>
              )}
              {effectiveCfg.use_sma_long && (
                <div className="prism-signal-metric-subrow">
                  <span className="prism-text-dim">{effectiveCfg.sma_long_period} SMA:</span>
                  <span className="prism-bold-val">
                    {indicators.sma_200
                      ? indicators.sma_200.toFixed(2)
                      : `N/A (<${effectiveCfg.sma_long_period} bars)`}
                  </span>
                </div>
              )}
            </div>
          </div>
        )}

        {effectiveCfg.use_rsi && (
          <div className="prism-signal-metric-tile">
            <span className="prism-signal-metric-tile__title">RSI ({effectiveCfg.rsi_period}-Period)</span>
            <div className="prism-signal-metric-main">
              <span className="prism-signal-metric-hero-val">{rsiVal?.toFixed(1) ?? '—'}</span>
              <span
                className={`prism-signal-metric-subbadge ${
                  rsiVal !== null && rsiVal !== undefined && rsiVal > effectiveCfg.rsi_overbought
                    ? 'prism-subbadge--warning'
                    : rsiVal !== null && rsiVal !== undefined && rsiVal < effectiveCfg.rsi_oversold
                    ? 'prism-subbadge--info'
                    : rsiVal !== null &&
                      rsiVal !== undefined &&
                      rsiVal >= effectiveCfg.rsi_constructive_min
                    ? 'prism-subbadge--positive'
                    : 'prism-subbadge--neutral'
                }`}
              >
                {rsiVal !== null && rsiVal !== undefined && rsiVal > effectiveCfg.rsi_overbought
                  ? `Overbought (>${effectiveCfg.rsi_overbought})`
                  : rsiVal !== null && rsiVal !== undefined && rsiVal < effectiveCfg.rsi_oversold
                  ? `Oversold (<${effectiveCfg.rsi_oversold})`
                  : rsiVal !== null &&
                    rsiVal !== undefined &&
                    rsiVal >= effectiveCfg.rsi_constructive_min
                  ? `Constructive (${effectiveCfg.rsi_constructive_min}-${effectiveCfg.rsi_overbought})`
                  : `Weak (${effectiveCfg.rsi_oversold}-${effectiveCfg.rsi_constructive_min})`}
              </span>
            </div>
            <span className="prism-text-dim prism-text-micro">Wilder's Smoothed Momentum</span>
          </div>
        )}

        {effectiveCfg.use_macd && (
          <div className="prism-signal-metric-tile">
            <span className="prism-signal-metric-tile__title">
              MACD ({effectiveCfg.macd_fast}, {effectiveCfg.macd_slow}, {effectiveCfg.macd_signal})
            </span>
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
                  {indicators.macd_histogram !== null &&
                  indicators.macd_histogram !== undefined &&
                  indicators.macd_histogram >= 0
                    ? '+'
                    : ''}
                  {indicators.macd_histogram?.toFixed(2) ?? '—'}
                </span>
              </div>
            </div>
          </div>
        )}

        {effectiveCfg.use_volume && (
          <div className="prism-signal-metric-tile">
            <span className="prism-signal-metric-tile__title">Volume Dynamics</span>
            <div className="prism-signal-metric-main">
              <span className="prism-signal-metric-hero-val">
                {indicators.volume_ratio !== null && indicators.volume_ratio !== undefined
                  ? `${indicators.volume_ratio.toFixed(2)}x`
                  : '—'}
              </span>
              <span
                className={`prism-signal-metric-subbadge ${
                  indicators.volume_ratio !== null &&
                  indicators.volume_ratio !== undefined &&
                  indicators.volume_ratio >= effectiveCfg.volume_min_ratio
                    ? 'prism-subbadge--positive'
                    : 'prism-subbadge--neutral'
                }`}
              >
                {indicators.volume_ratio !== null &&
                indicators.volume_ratio !== undefined &&
                indicators.volume_ratio >= effectiveCfg.volume_min_ratio
                  ? `Above ${effectiveCfg.volume_min_ratio}x Target`
                  : `Below ${effectiveCfg.volume_min_ratio}x Target`}
              </span>
            </div>
            <span className="prism-text-dim prism-text-micro">
              {effectiveCfg.volume_period}-Day Avg:{' '}
              {indicators.volume_sma_20 ? indicators.volume_sma_20.toLocaleString() : '—'}
            </span>
          </div>
        )}

        {effectiveCfg.use_atr && (
          <div className="prism-signal-metric-tile">
            <span className="prism-signal-metric-tile__title">
              Volatility (ATR {effectiveCfg.atr_period})
            </span>
            <div className="prism-signal-metric-tile__rows">
              <div className="prism-signal-metric-subrow">
                <span className="prism-text-dim">Daily True Range:</span>
                <span className="prism-bold-val">±{indicators.atr_14?.toFixed(2) ?? '—'}</span>
              </div>
              <div className="prism-signal-metric-subrow">
                <span className="prism-text-dim">ATR / Price Ratio:</span>
                <span className="prism-bold-val">
                  {indicators.atr_14 && indicators.current_price > 0
                    ? `${((indicators.atr_14 / indicators.current_price) * 100).toFixed(1)}% (max ${atrMaxPct}%)`
                    : '—'}
                </span>
              </div>
              <div className="prism-signal-metric-subrow">
                <span className="prism-text-dim">Valid Sample:</span>
                <span className="prism-bold-val">{data_quality.valid_bars} bars</span>
              </div>
            </div>
          </div>
        )}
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
