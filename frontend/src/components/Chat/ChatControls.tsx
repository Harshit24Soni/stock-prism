import React, { useState, useRef, useEffect } from 'react';
import type { ThreadSummary } from '../../services/chatApi';

interface ChatControlsProps {
  threads: ThreadSummary[];
  activeThreadId: string | null;
  onSelectThread: (threadId: string) => void;
  onNewChat: () => void;
  onDeleteThread: (threadId: string) => void;
  isLoading?: boolean;
}

export const ChatControls: React.FC<ChatControlsProps> = ({
  threads,
  activeThreadId,
  onSelectThread,
  onNewChat,
  onDeleteThread,
  isLoading = false,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Close dropdown on outside click
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsOpen(false);
      }
    }
    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [isOpen]);

  const activeThread = threads.find((t) => t.id === activeThreadId);
  const displayTitle = activeThread ? activeThread.title : 'New Conversation';

  const formatTimestamp = (dateStr: string) => {
    try {
      const d = new Date(dateStr);
      return d.toLocaleDateString(undefined, {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
    } catch {
      return '';
    }
  };

  return (
    <div className="prism-chat-controls">
      {/* Left: Conversations Dropdown */}
      <div className="prism-chat-controls__dropdown-container" ref={dropdownRef}>
        <button
          className={`prism-chat-controls__trigger ${isOpen ? 'prism-chat-controls__trigger--open' : ''}`}
          onClick={() => setIsOpen(!isOpen)}
          aria-haspopup="listbox"
          aria-expanded={isOpen}
          title="Switch conversation"
        >
          <span className="prism-chat-controls__trigger-icon">💬</span>
          <span className="prism-chat-controls__trigger-title" title={displayTitle}>
            {displayTitle}
          </span>
          <span className="prism-chat-controls__chevron">{isOpen ? '▲' : '▼'}</span>
        </button>

        {isOpen && (
          <div className="prism-chat-controls__menu" role="listbox">
            <div className="prism-chat-controls__menu-header">
              <span>Past Conversations ({threads.length})</span>
            </div>

            <div className="prism-chat-controls__menu-list">
              {threads.length === 0 ? (
                <div className="prism-chat-controls__menu-empty">
                  No previous conversations found.
                </div>
              ) : (
                threads.map((thread) => {
                  const isSelected = thread.id === activeThreadId;
                  return (
                    <div
                      key={thread.id}
                      className={`prism-chat-controls__item ${
                        isSelected ? 'prism-chat-controls__item--selected' : ''
                      }`}
                      onClick={() => {
                        onSelectThread(thread.id);
                        setIsOpen(false);
                      }}
                      role="option"
                      aria-selected={isSelected}
                    >
                      <div className="prism-chat-controls__item-body">
                        <span className="prism-chat-controls__item-title">
                          {thread.title}
                        </span>
                        <div className="prism-chat-controls__item-meta">
                          <span>{formatTimestamp(thread.updated_at)}</span>
                          {thread.message_count > 0 && (
                            <span className="prism-chat-controls__count-badge">
                              {thread.message_count} msgs
                            </span>
                          )}
                        </div>
                      </div>

                      <button
                        className="prism-chat-controls__delete-btn"
                        onClick={(e) => {
                          e.stopPropagation();
                          if (window.confirm(`Delete conversation "${thread.title}"?`)) {
                            onDeleteThread(thread.id);
                          }
                        }}
                        title="Delete conversation"
                        aria-label={`Delete conversation ${thread.title}`}
                      >
                        ✕
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        )}
      </div>

      {/* Right: Prominent New Chat Button */}
      <button
        className="prism-chat-controls__new-btn"
        onClick={() => {
          setIsOpen(false);
          onNewChat();
        }}
        disabled={isLoading}
        title="Start a new conversation"
      >
        <span className="prism-chat-controls__new-icon">+</span>
        <span>New Chat</span>
      </button>
    </div>
  );
};
