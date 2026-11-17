// Watchlist Local Storage Abstraction Service for Stock Prism Phase 1

export interface WatchlistItem {
  symbol: string
  name: string
  addedAt: string
  exchange?: string
  currency?: string
}

const STORAGE_KEY = 'stock_prism_watchlist'

// Default starter items for new users (prominent Indian equities)
const DEFAULT_WATCHLIST: WatchlistItem[] = [
  { symbol: 'RELIANCE.NS', name: 'Reliance Industries Ltd', addedAt: new Date().toISOString(), exchange: 'NSE', currency: 'INR' },
  { symbol: 'TCS.NS', name: 'Tata Consultancy Services Ltd', addedAt: new Date().toISOString(), exchange: 'NSE', currency: 'INR' },
  { symbol: 'HDFCBANK.NS', name: 'HDFC Bank Ltd', addedAt: new Date().toISOString(), exchange: 'NSE', currency: 'INR' },
  { symbol: 'INFY.NS', name: 'Infosys Ltd', addedAt: new Date().toISOString(), exchange: 'NSE', currency: 'INR' },
  { symbol: 'JIOFIN.NS', name: 'Jio Financial Services Ltd', addedAt: new Date().toISOString(), exchange: 'NSE', currency: 'INR' },
]

export const watchlistService = {
  getWatchlist(): WatchlistItem[] {
    try {
      const data = localStorage.getItem(STORAGE_KEY)
      if (!data) {
        this.saveWatchlist(DEFAULT_WATCHLIST)
        return DEFAULT_WATCHLIST
      }
      const parsed = JSON.parse(data)
      if (Array.isArray(parsed)) {
        return parsed.filter(item => item && typeof item.symbol === 'string')
      }
      return DEFAULT_WATCHLIST
    } catch (err) {
      console.warn('Could not read watchlist from localStorage:', err)
      return DEFAULT_WATCHLIST
    }
  },

  saveWatchlist(items: WatchlistItem[]): void {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(items))
    } catch (err) {
      console.error('Could not save watchlist to localStorage:', err)
    }
  },

  addToWatchlist(item: Omit<WatchlistItem, 'addedAt'>): boolean {
    const list = this.getWatchlist()
    const normSym = item.symbol.trim().toUpperCase()

    // Prevent duplicate entries by normalized symbol
    if (list.some(w => w.symbol.trim().toUpperCase() === normSym)) {
      return false
    }

    const newItem: WatchlistItem = {
      ...item,
      symbol: normSym,
      addedAt: new Date().toISOString(),
    }
    const updated = [newItem, ...list]
    this.saveWatchlist(updated)
    return true
  },

  removeFromWatchlist(symbol: string): void {
    const list = this.getWatchlist()
    const normSym = symbol.trim().toUpperCase()
    const updated = list.filter(w => w.symbol.trim().toUpperCase() !== normSym)
    this.saveWatchlist(updated)
  },

  isWatched(symbol: string): boolean {
    const list = this.getWatchlist()
    const normSym = symbol.trim().toUpperCase()
    return list.some(w => w.symbol.trim().toUpperCase() === normSym)
  },
}

