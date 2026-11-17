import './App.css'
import '@crayonai/react-ui/styles/index.css'
import { useState, useCallback, useRef, useEffect, Component, type ErrorInfo, type ReactNode } from 'react'
import { Navigation, type ActiveTab } from './components/Navigation'
import { MarketOverview } from './components/MarketOverview'
import { StockSearch } from './components/StockSearch'
import { StockDetail } from './components/StockDetail'
import { WatchlistView } from './components/WatchlistView'
import { ChatScreen } from './components/Chat/ChatScreen'
import { fetchMarketOverview, type MarketOverviewResponse } from './services/marketApi'

// Helper to sanitize error text so secrets, tokens, or environment keys are never exposed in UI
function sanitizeError(text?: string | null): string {
  if (!text) return ''
  return text
    .replace(/gsk_[a-zA-Z0-9_-]+/g, '[REDACTED_API_KEY]')
    .replace(/AIza[0-9A-Za-z-_]{35}/g, '[REDACTED_API_KEY]')
    .replace(/sk-[a-zA-Z0-9_-]{20,}/g, '[REDACTED_API_KEY]')
    .replace(/bearer\s+[a-zA-Z0-9._-]+/gi, 'Bearer [REDACTED_TOKEN]')
    .replace(/api[_-]?key=[^&\s]+/gi, 'api_key=[REDACTED]')
}

// Error Boundary to prevent White Screen of Death on uncaught render errors
interface ErrorBoundaryProps {
  children: ReactNode
}

interface ErrorBoundaryState {
  hasError: boolean
  error: Error | null
  errorInfo: ErrorInfo | null
}

class ChatErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props)
    this.state = { hasError: false, error: null, errorInfo: null }
  }

  static getDerivedStateFromError(error: Error): Partial<ErrorBoundaryState> {
    return { hasError: true, error }
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('ChatErrorBoundary caught an error:', error, errorInfo)
    this.setState({ errorInfo })
  }

  handleReload = () => {
    this.setState({ hasError: false, error: null, errorInfo: null })
    window.location.reload()
  }

  render() {
    if (this.state.hasError) {
      const sanitizedMessage = sanitizeError(this.state.error?.message) || 'An unexpected rendering error occurred.'
      const sanitizedStack = sanitizeError(this.state.error?.stack)

      return (
        <div style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          minHeight: '100vh',
          backgroundColor: '#0a0a0f',
          color: '#ffffff',
          fontFamily: 'Inter, sans-serif',
          padding: '2rem',
          textAlign: 'center'
        }}>
          <h2 style={{ fontSize: '1.5rem', marginBottom: '1rem', color: '#ff6b6b' }}>
            ⚠️ Something went wrong in the interface
          </h2>
          <p style={{ maxWidth: '500px', color: 'rgba(255,255,255,0.7)', marginBottom: '1.5rem' }}>
            {sanitizedMessage}
          </p>
          {sanitizedStack && (
            <details style={{ textAlign: 'left', maxWidth: '700px', margin: '0 auto 1.5rem', background: 'rgba(255,255,255,0.05)', padding: '1rem', borderRadius: '8px', fontSize: '0.8rem', color: '#cbd5e1', overflowX: 'auto' }}>
              <summary style={{ cursor: 'pointer', marginBottom: '0.5rem', fontWeight: 600 }}>Error Details & Stack Trace</summary>
              <pre style={{ margin: 0, whiteSpace: 'pre-wrap' }}>{sanitizedStack}</pre>
            </details>
          )}
          <button
            onClick={this.handleReload}
            style={{
              padding: '0.75rem 1.5rem',
              backgroundColor: '#3b82f6',
              color: '#ffffff',
              border: 'none',
              borderRadius: '8px',
              cursor: 'pointer',
              fontWeight: 500,
              fontSize: '1rem'
            }}
          >
            Reload Chat
          </button>
        </div>
      )
    }

    return this.props.children
  }
}

// Recommendation data
const RECOMMENDATIONS = [
  {
    icon: '📊',
    text: "Analyze the Indian stock market with today's key signals"
  },
  {
    icon: '🧭',
    text: "Analyse Conditions of Large, Mid and Small Cap in Indian Market"
  },
  {
    icon: '📰',
    text: 'Track major stock market events shaping investor sentiment'
  },
  {
    icon: '🌍',
    text: 'How global news connects with Indian market movements'
  }
]

// Custom hook for sending messages programmatically
function useMessageSender() {
  const isSubmittingRef = useRef(false)

  const sendMessage = useCallback((text: string) => {
    // Guard against rapid duplicate clicks or in-flight submissions
    if (isSubmittingRef.current) {
      return
    }
    isSubmittingRef.current = true

    // Set flag to prevent sidebar toggle
    document.body.setAttribute('data-programmatic-interaction', 'true')

    // Small delay to ensure C1Chat is ready
    setTimeout(() => {
      const inputElement = document.querySelector(
        'textarea, input[type="text"], [contenteditable="true"]'
      ) as HTMLTextAreaElement | HTMLInputElement | HTMLElement

      if (inputElement) {
        if ('value' in inputElement) {
          const nativeInputValueSetter = Object.getOwnPropertyDescriptor(
            inputElement instanceof HTMLTextAreaElement
              ? window.HTMLTextAreaElement.prototype
              : window.HTMLInputElement.prototype,
            'value'
          )?.set

          if (nativeInputValueSetter) {
            nativeInputValueSetter.call(inputElement, text)
          }

          inputElement.dispatchEvent(new Event('input', { bubbles: true }))
          inputElement.dispatchEvent(new Event('change', { bubbles: true }))
        } else if (inputElement.isContentEditable) {
          inputElement.textContent = text
          inputElement.dispatchEvent(new Event('input', { bubbles: true }))
        }

        setTimeout(() => {
          const sendButton = document.querySelector(
            'button[type="submit"], button[aria-label*="send" i], button[data-testid*="send" i]'
          ) as HTMLButtonElement

          if (sendButton) {
            sendButton.click()
          } else {
            const form = inputElement.closest('form')
            if (form) {
              form.requestSubmit()
            }
          }

          setTimeout(() => {
            document.body.removeAttribute('data-programmatic-interaction')
            isSubmittingRef.current = false
          }, 1500)
        }, 300)
      } else {
        document.body.removeAttribute('data-programmatic-interaction')
        isSubmittingRef.current = false
      }
    }, 150)
  }, [])

  return sendMessage
}

// Main App Component
function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('dashboard')
  const [selectedSymbol, setSelectedSymbol] = useState<string>('RELIANCE.NS')

  // Market Overview State
  const [overview, setOverview] = useState<MarketOverviewResponse | null>(null)
  const [loadingOverview, setLoadingOverview] = useState<boolean>(true)
  const [overviewError, setOverviewError] = useState<string | null>(null)

  // Chat Recommendations State
  const [showRecommendations, setShowRecommendations] = useState(true)
  const [hasMessages, setHasMessages] = useState(false)
  const sendMessage = useMessageSender()
  const chatContainerRef = useRef<HTMLDivElement>(null)
  const clickLockRef = useRef(false)

  // Load Overview Data
  const loadOverview = useCallback(async () => {
    setLoadingOverview(true)
    setOverviewError(null)
    try {
      const data = await fetchMarketOverview()
      setOverview(data)
    } catch (err: unknown) {
      console.error('Failed to load market overview:', err)
      setOverviewError('Unable to load market benchmark data. Please verify network or backend status.')
    } finally {
      setLoadingOverview(false)
    }
  }, [])

  // Initial load overview data asynchronously
  useEffect(() => {
    let ignore = false
    fetchMarketOverview()
      .then(data => {
        if (!ignore) {
          setOverview(data)
          setLoadingOverview(false)
        }
      })
      .catch(err => {
        if (!ignore) {
          console.error('Failed to load market overview:', err)
          setOverviewError('Unable to load market benchmark data. Please verify network or backend status.')
          setLoadingOverview(false)
        }
      })

    return () => {
      ignore = true
    }
  }, [])

  const handleStockSelected = (symbol: string) => {
    setSelectedSymbol(symbol)
    setActiveTab('dashboard')
  }

  const handleAskAIFromStock = (promptText: string) => {
    setActiveTab('chat')
    setShowRecommendations(false)
    setHasMessages(true)
    setTimeout(() => {
      sendMessage(promptText)
    }, 300)
  }

  const handleRecommendationClick = useCallback((text: string) => {
    if (clickLockRef.current) return
    clickLockRef.current = true
    setTimeout(() => {
      clickLockRef.current = false
    }, 2000)

    setShowRecommendations(false)
    setHasMessages(true)
    sendMessage(text)
  }, [sendMessage])

  // Watch for user input in chat to hide recommendations
  useEffect(() => {
    if (activeTab !== 'chat') return

    const handleInput = () => {
      if (showRecommendations) {
        setHasMessages(true)
        setShowRecommendations(false)
      }
    }

    const handleSubmit = () => {
      setHasMessages(true)
      setShowRecommendations(false)
    }

    const timeout = setTimeout(() => {
      const inputElement = document.querySelector('textarea, input[type="text"]')
      if (inputElement) {
        inputElement.addEventListener('input', handleInput)
        inputElement.addEventListener('keydown', handleInput)
      }

      const form = document.querySelector('form')
      if (form) {
        form.addEventListener('submit', handleSubmit)
      }

      document.addEventListener('click', (e) => {
        const target = e.target as HTMLElement
        if (
          target.matches('button[type="submit"], button[aria-label*="send" i]') ||
          target.closest('button[type="submit"], button[aria-label*="send" i]')
        ) {
          handleSubmit()
        }
      })
    }, 500)

    return () => {
      clearTimeout(timeout)
      const inputElement = document.querySelector('textarea, input[type="text"]')
      if (inputElement) {
        inputElement.removeEventListener('input', handleInput)
        inputElement.removeEventListener('keydown', handleInput)
      }
      const form = document.querySelector('form')
      if (form) {
        form.removeEventListener('submit', handleSubmit)
      }
    }
  }, [activeTab, showRecommendations])

  // Inject recommendations into C1Chat DOM
  useEffect(() => {
    if (activeTab !== 'chat' || !showRecommendations || hasMessages) {
      const injected = document.querySelector('.recommendations-overlay')
      if (injected) injected.remove()
      return
    }

    const injectRecommendations = () => {
      if (document.querySelector('.recommendations-overlay')) return

      const inputElement = document.querySelector('textarea, input[type="text"]')
      if (!inputElement) return

      const targetContainer = inputElement.closest('[class*="container"], [class*="wrapper"], form, div') as HTMLElement
      if (!targetContainer) return

      const overlay = document.createElement('div')
      overlay.className = 'recommendations-overlay'

      const container = document.createElement('div')
      container.className = 'recommendations-container'

      RECOMMENDATIONS.forEach((rec) => {
        const box = document.createElement('div')
        box.className = 'recommendation-box'
        box.setAttribute('role', 'button')
        box.setAttribute('tabindex', '0')

        const icon = document.createElement('span')
        icon.className = 'recommendation-icon'
        icon.textContent = rec.icon

        const text = document.createElement('p')
        text.className = 'recommendation-text'
        text.textContent = rec.text

        box.appendChild(icon)
        box.appendChild(text)

        box.addEventListener('click', (e) => {
          e.preventDefault()
          e.stopPropagation()
          e.stopImmediatePropagation()
          handleRecommendationClick(rec.text)
        }, { capture: true })

        container.appendChild(box)
      })

      overlay.appendChild(container)
      targetContainer.insertAdjacentElement('beforebegin', overlay)
    }

    const timeout1 = setTimeout(injectRecommendations, 500)
    const timeout2 = setTimeout(injectRecommendations, 1000)

    return () => {
      clearTimeout(timeout1)
      clearTimeout(timeout2)
      const injected = document.querySelector('.recommendations-overlay')
      if (injected) injected.remove()
    }
  }, [activeTab, showRecommendations, hasMessages, handleRecommendationClick])

  return (
    <div className="prism-app-root">
      {/* Top Main Navigation */}
      <Navigation
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        marketStatus={overview?.market_status}
      />

      {/* Main Content Area */}
      <main className="prism-main-content">
        {/* VIEW 1: Market Dashboard (Default) */}
        {activeTab === 'dashboard' && (
          <div className="prism-dashboard-layout">
            {/* Top Search Bar */}
            <div className="prism-dashboard-search-row">
              <StockSearch onSelectStock={handleStockSelected} />
            </div>

            {/* Benchmark Indices (NIFTY 50 and SENSEX) */}
            <MarketOverview
              indices={overview?.indices || []}
              marketStatus={overview?.market_status || 'Closed'}
              marketHoursNote={overview?.market_hours_note || 'Regular NSE/BSE Trading Hours'}
              provider={overview?.provider || 'Yahoo Finance (Delayed)'}
              loading={loadingOverview}
              error={overviewError}
              onRefresh={loadOverview}
            />

            {/* Selected Stock Detail & Interactive Chart */}
            {selectedSymbol && (
              <StockDetail
                symbol={selectedSymbol}
                onAskAI={handleAskAIFromStock}
              />
            )}
          </div>
        )}

        {/* VIEW 2: Personal Watchlist */}
        {activeTab === 'watchlist' && (
          <div className="prism-watchlist-layout">
            <WatchlistView
              onSelectStock={handleStockSelected}
              onNavigateToSearch={() => setActiveTab('dashboard')}
            />
          </div>
        )}

        {/* VIEW 3: AI Research Chat (Option B Controls + Full Width Canvas) */}
        <div
          className="prism-chat-tab-container"
          style={{ display: activeTab === 'chat' ? 'flex' : 'none' }}
          ref={chatContainerRef}
        >
          <ChatErrorBoundary>
            <ChatScreen />
          </ChatErrorBoundary>
        </div>
      </main>
    </div>
  )
}

export default App
