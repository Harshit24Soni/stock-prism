import React from 'react'

export type ActiveTab = 'dashboard' | 'watchlist' | 'chat'

interface NavigationProps {
  activeTab: ActiveTab
  onSelectTab: (tab: ActiveTab) => void
  marketStatus?: 'Open' | 'Closed'
}

export const Navigation: React.FC<NavigationProps> = ({ activeTab, onSelectTab, marketStatus }) => {
  return (
    <header className="prism-navbar">
      <div className="prism-navbar__brand" onClick={() => onSelectTab('dashboard')} role="button" tabIndex={0}>
        <div className="prism-navbar__logo-box">
          <span className="prism-navbar__logo-icon">◈</span>
        </div>
        <div className="prism-navbar__titles">
          <span className="prism-navbar__title">STOCK PRISM</span>
          <span className="prism-navbar__subtitle">Research & Signal Platform</span>
        </div>
      </div>

      <nav className="prism-navbar__nav" aria-label="Main Navigation">
        <button
          className={`prism-navbar__tab ${activeTab === 'dashboard' ? 'prism-navbar__tab--active' : ''}`}
          onClick={() => onSelectTab('dashboard')}
          aria-current={activeTab === 'dashboard' ? 'page' : undefined}
        >
          <span className="prism-navbar__tab-icon">📊</span>
          <span>Market Dashboard</span>
        </button>

        <button
          className={`prism-navbar__tab ${activeTab === 'watchlist' ? 'prism-navbar__tab--active' : ''}`}
          onClick={() => onSelectTab('watchlist')}
          aria-current={activeTab === 'watchlist' ? 'page' : undefined}
        >
          <span className="prism-navbar__tab-icon">★</span>
          <span>Watchlist</span>
        </button>

        <button
          className={`prism-navbar__tab ${activeTab === 'chat' ? 'prism-navbar__tab--active' : ''}`}
          onClick={() => onSelectTab('chat')}
          aria-current={activeTab === 'chat' ? 'page' : undefined}
        >
          <span className="prism-navbar__tab-icon">💬</span>
          <span>AI Research Chat</span>
        </button>
      </nav>

      <div className="prism-navbar__status-badge">
        <span
          className={`prism-status-indicator ${
            marketStatus === 'Open' ? 'prism-status-indicator--open' : 'prism-status-indicator--closed'
          }`}
        />
        <span className="prism-status-label">
          NSE/BSE: {marketStatus || 'Connecting...'}
        </span>
      </div>
    </header>
  )
}

