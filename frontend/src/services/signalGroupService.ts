// Saved Technical Signal Groups & Active Config Persistence Service

import { DEFAULT_SIGNAL_CONFIG, type SignalConfig } from './marketApi'

export interface SignalGroup {
  id: string
  name: string
  description?: string
  config: SignalConfig
  isBuiltIn?: boolean
  createdAt: string
}

const CUSTOM_GROUPS_KEY = 'stock_prism_signal_groups'
const ACTIVE_GROUP_ID_KEY = 'stock_prism_active_signal_group'
const ACTIVE_CONFIG_KEY = 'stock_prism_active_signal_config'

const BUILT_IN_GROUPS: SignalGroup[] = [
  {
    id: 'builtin-balanced',
    name: 'Default Balanced',
    description: 'All 7 standard signals (EMA 20, SMA 50/200, RSI 14, MACD, Volume, ATR)',
    config: { ...DEFAULT_SIGNAL_CONFIG },
    isBuiltIn: true,
    createdAt: '2026-01-01T00:00:00.000Z',
  },
  {
    id: 'builtin-trend',
    name: 'Trend Following',
    description: 'EMA 20 + SMA 50/200 + MACD trend-structure rules only',
    config: {
      ...DEFAULT_SIGNAL_CONFIG,
      use_ema_short: true,
      use_sma_medium: true,
      use_sma_long: true,
      use_rsi: false,
      use_macd: true,
      use_volume: false,
      use_atr: false,
    },
    isBuiltIn: true,
    createdAt: '2026-01-01T00:00:00.000Z',
  },
  {
    id: 'builtin-swing',
    name: 'Fast Swing',
    description: 'Responsive EMA 9, SMA 20, RSI 14 (45-75), MACD (8,21,5), ATR 10',
    config: {
      ...DEFAULT_SIGNAL_CONFIG,
      use_ema_short: true,
      use_sma_medium: true,
      use_sma_long: false,
      use_rsi: true,
      use_macd: true,
      use_volume: true,
      use_atr: true,
      ema_short_period: 9,
      sma_medium_period: 20,
      rsi_period: 14,
      rsi_oversold: 30,
      rsi_constructive_min: 45,
      rsi_overbought: 75,
      macd_fast: 8,
      macd_slow: 21,
      macd_signal: 5,
      atr_period: 10,
      atr_max_volatility_ratio: 0.04,
    },
    isBuiltIn: true,
    createdAt: '2026-01-01T00:00:00.000Z',
  },
  {
    id: 'builtin-strict-breakout',
    name: 'Strict Volume & Low Volatility',
    description: 'Requires Volume >= 1.2x and blocks high-ATR (>4%) setups',
    config: {
      ...DEFAULT_SIGNAL_CONFIG,
      volume_min_ratio: 1.2,
      volume_require_confirmation: true,
      atr_max_volatility_ratio: 0.04,
      atr_avoid_high_volatility: true,
    },
    isBuiltIn: true,
    createdAt: '2026-01-01T00:00:00.000Z',
  },
]

function normalizeConfig(raw: Partial<SignalConfig> | undefined | null): SignalConfig {
  return {
    ...DEFAULT_SIGNAL_CONFIG,
    ...(raw && typeof raw === 'object' ? raw : {}),
  }
}

export const signalGroupService = {
  getCustomGroups(): SignalGroup[] {
    try {
      const raw = localStorage.getItem(CUSTOM_GROUPS_KEY)
      if (!raw) return []
      const parsed = JSON.parse(raw)
      if (!Array.isArray(parsed)) return []
      return parsed
        .filter((g): g is SignalGroup => Boolean(g && typeof g.id === 'string' && typeof g.name === 'string'))
        .map(g => ({
          ...g,
          isBuiltIn: false,
          config: normalizeConfig(g.config),
        }))
    } catch (err) {
      console.warn('Could not load saved signal groups:', err)
      return []
    }
  },

  getAllGroups(): SignalGroup[] {
    return [...BUILT_IN_GROUPS, ...this.getCustomGroups()]
  },

  saveCustomGroups(groups: SignalGroup[]): void {
    try {
      const sanitized = groups.filter(g => !g.isBuiltIn)
      localStorage.setItem(CUSTOM_GROUPS_KEY, JSON.stringify(sanitized))
    } catch (err) {
      console.error('Could not persist signal groups:', err)
    }
  },

  createGroup(name: string, config: SignalConfig, description?: string): SignalGroup {
    const trimmed = name.trim() || 'Custom Signal Group'
    const newGroup: SignalGroup = {
      id: `custom-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      name: trimmed,
      description: description?.trim() || undefined,
      config: normalizeConfig(config),
      isBuiltIn: false,
      createdAt: new Date().toISOString(),
    }
    const existing = this.getCustomGroups()
    this.saveCustomGroups([...existing, newGroup])
    this.setActiveGroupId(newGroup.id)
    this.saveActiveConfig(newGroup.config)
    return newGroup
  },

  updateGroup(id: string, config: SignalConfig): SignalGroup[] {
    const updated = this.getCustomGroups().map(g =>
      g.id === id ? { ...g, config: normalizeConfig(config) } : g
    )
    this.saveCustomGroups(updated)
    return [...BUILT_IN_GROUPS, ...updated]
  },

  deleteGroup(id: string): SignalGroup[] {
    const remaining = this.getCustomGroups().filter(g => g.id !== id)
    this.saveCustomGroups(remaining)
    if (this.getActiveGroupId() === id) {
      this.setActiveGroupId(null)
    }
    return [...BUILT_IN_GROUPS, ...remaining]
  },

  getActiveGroupId(): string | null {
    try {
      const id = localStorage.getItem(ACTIVE_GROUP_ID_KEY)
      if (!id) return 'builtin-balanced'
      return id
    } catch {
      return 'builtin-balanced'
    }
  },

  setActiveGroupId(id: string | null): void {
    try {
      if (id) {
        localStorage.setItem(ACTIVE_GROUP_ID_KEY, id)
      } else {
        localStorage.removeItem(ACTIVE_GROUP_ID_KEY)
      }
    } catch {
      // Ignore storage errors
    }
  },

  getActiveConfig(): SignalConfig {
    try {
      const raw = localStorage.getItem(ACTIVE_CONFIG_KEY)
      if (raw) {
        return normalizeConfig(JSON.parse(raw))
      }
    } catch {
      // Ignore storage errors
    }
    return { ...DEFAULT_SIGNAL_CONFIG }
  },

  saveActiveConfig(config: SignalConfig): void {
    try {
      localStorage.setItem(ACTIVE_CONFIG_KEY, JSON.stringify(normalizeConfig(config)))
    } catch {
      // Ignore storage errors
    }
  },

  configsEqual(a: SignalConfig, b: SignalConfig): boolean {
    const keys = Object.keys(DEFAULT_SIGNAL_CONFIG) as (keyof SignalConfig)[]
    return keys.every(k => a[k] === b[k])
  },
}
