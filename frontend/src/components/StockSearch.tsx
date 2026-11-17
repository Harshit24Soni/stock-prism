import React, { useState, useEffect, useRef } from 'react'
import { searchStocks, type SearchResultItem } from '../services/marketApi'

interface StockSearchProps {
  onSelectStock: (symbol: string) => void
  placeholder?: string
}

export const StockSearch: React.FC<StockSearchProps> = ({
  onSelectStock,
  placeholder = 'Search by company name or ticker (e.g., Reliance, Jio, TCS, AAPL)...'
}) => {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<SearchResultItem[]>([])
  const [loading, setLoading] = useState(false)
  const [isOpen, setIsOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const containerRef = useRef<HTMLDivElement>(null)
  const abortControllerRef = useRef<AbortController | null>(null)

  // Debounced search effect
  useEffect(() => {
    const trimmed = query.trim()
    if (!trimmed || trimmed.length < 2) {
      return
    }

    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
    }
    const controller = new AbortController()
    abortControllerRef.current = controller

    const timer = setTimeout(async () => {
      setLoading(true)
      setError(null)
      try {
        const resp = await searchStocks(trimmed, controller.signal)
        setResults(resp.results || [])
        setIsOpen(true)
      } catch (err: unknown) {
        if (err instanceof DOMException && err.name === 'AbortError') return
        console.error('Stock search failed:', err)
        setError('Failed to search stocks. Please try again.')
      } finally {
        setLoading(false)
      }
    }, 280)

    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [query])

  // Click outside listener to close dropdown
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setIsOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  const handleSelect = (symbol: string) => {
    onSelectStock(symbol)
    setIsOpen(false)
    setQuery('')
  }

  return (
    <div className="prism-search" ref={containerRef}>
      <div className="prism-search__input-wrapper">
        <span className="prism-search__icon" aria-hidden="true">🔍</span>
        <input
          type="text"
          className="prism-search__input"
          placeholder={placeholder}
          value={query}
          onChange={e => {
            const val = e.target.value
            setQuery(val)
            if (val.trim().length < 2) {
              setResults([])
              setLoading(false)
              setIsOpen(false)
            }
          }}
          onFocus={() => results.length > 0 && setIsOpen(true)}
          aria-label="Search stocks"
          autoComplete="off"
        />
        {loading && <span className="prism-search__spinner" title="Searching...">⏳</span>}
        {query && !loading && (
          <button
            className="prism-search__clear"
            onClick={() => { setQuery(''); setResults([]); setIsOpen(false) }}
            aria-label="Clear search input"
          >
            ✕
          </button>
        )}
      </div>

      {isOpen && (
        <div className="prism-search__dropdown" role="listbox">
          {results.length > 0 ? (
            results.map(item => (
              <div
                key={item.symbol}
                className="prism-search__item"
                role="option"
                aria-selected={false}
                tabIndex={0}
                onClick={() => handleSelect(item.symbol)}
                onKeyDown={e => e.key === 'Enter' && handleSelect(item.symbol)}
              >
                <div className="prism-search__item-left">
                  <span className="prism-search__symbol">{item.symbol}</span>
                  <span className="prism-search__name">{item.name}</span>
                </div>
                <div className="prism-search__item-right">
                  <span className="prism-search__badge">{item.exchange}</span>
                  {item.disambiguation_hint && (
                    <span className="prism-search__hint">{item.disambiguation_hint}</span>
                  )}
                </div>
              </div>
            ))
          ) : (
            !loading && (
              <div className="prism-search__no-results">
                {error ? `⚠️ ${error}` : `No stocks found matching "${query}". Try symbol like RELIANCE.NS, TCS.NS, or AAPL.`}
              </div>
            )
          )}
        </div>
      )}
    </div>
  )
}

