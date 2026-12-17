import '@crayonai/react-ui/styles/index.css';
import React, { useState, useEffect, useCallback, useRef } from 'react';
import { C1Chat, ThemeProvider, useThreadListManager, useThreadManager } from '@thesysai/genui-sdk';
import { ChatControls } from './ChatControls';
import {
  fetchThreads,
  createThread as createThreadApi,
  deleteThread as deleteThreadApi,
  getThreadDetail,
  type ThreadSummary,
} from '../../services/chatApi';
import { toGenUIMessages } from '../../services/messageConverter';
import { getOrCreateSessionToken } from '../../services/session';

const API_BASE = import.meta.env.VITE_API_URL
  ? import.meta.env.VITE_API_URL.replace(/\/api\/chat\/?$/, '')
  : 'http://localhost:8000';

const ACTIVE_THREAD_STORAGE_KEY = 'stock_prism_active_thread_id';

interface ChatScreenProps {
  onBackToDashboard?: () => void;
}

export const ChatScreen: React.FC<ChatScreenProps> = () => {
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [loadingThreads, setLoadingThreads] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const initialRestoreDoneRef = useRef(false);
  const loadSeqRef = useRef(0);
  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  // Load threads list from backend
  const loadThreads = useCallback(async () => {
    setLoadingThreads(true);
    try {
      const data = await fetchThreads();
      if (isMountedRef.current) {
        setThreads(data);
        setLoadError(null);
      }
      return data;
    } catch (err) {
      console.warn('Could not load threads:', err);
      return [];
    } finally {
      if (isMountedRef.current) {
        setLoadingThreads(false);
      }
    }
  }, []);

  // Configure SDK threadListManager
  const threadListManager = useThreadListManager({
    fetchThreadList: async () => {
      const data = await fetchThreads();
      setThreads(data);
      return data.map((t) => ({
        threadId: t.id,
        title: t.title,
        createdAt: new Date(t.created_at),
      }));
    },
    createThread: async (firstMessage: any) => {
      const promptText = firstMessage?.message || 'New Conversation';
      const title = promptText.length > 40 ? promptText.slice(0, 40) + '...' : promptText;
      const created = await createThreadApi(title);
      try {
        localStorage.setItem(ACTIVE_THREAD_STORAGE_KEY, created.id);
      } catch {
        // ignore storage quota error
      }
      await loadThreads();
      return {
        threadId: created.id,
        title: created.title,
        createdAt: new Date(created.created_at),
      };
    },
    deleteThread: async (threadId: string) => {
      await deleteThreadApi(threadId);
      await loadThreads();
    },
    updateThread: async (thread: any) => {
      return thread;
    },
    onSwitchToNew: () => {
      try {
        localStorage.removeItem(ACTIVE_THREAD_STORAGE_KEY);
      } catch {
        // ignore
      }
    },
    onSelectThread: (threadId: string) => {
      try {
        localStorage.setItem(ACTIVE_THREAD_STORAGE_KEY, threadId);
      } catch {
        // ignore
      }
    },
  });

  // Configure SDK threadManager with custom loadThread and processMessage
  const threadManager = useThreadManager({
    threadListManager,
    apiUrl: `${API_BASE}/api/chat`,
    onUpdateMessage: () => {
      // Message updated callback
    },
    loadThread: async (threadId: string) => {
      const seq = ++loadSeqRef.current;
      try {
        const detail = await getThreadDetail(threadId);
        // Guard against stale response overwriting newer thread selection
        if (seq !== loadSeqRef.current || !isMountedRef.current) {
          return [];
        }
        setLoadError(null);
        return toGenUIMessages(detail.messages || []);
      } catch (err) {
        console.error('Failed to load conversation history:', err);
        if (seq === loadSeqRef.current && isMountedRef.current) {
          setLoadError('Unable to load conversation messages. Please retry or start a new chat.');
        }
        return [];
      }
    },
    processMessage: async ({ threadId, messages, responseId, abortController }: any) => {
      const lastUserMsg = messages[messages.length - 1];
      const res = await fetch(`${API_BASE}/api/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Session-Token': getOrCreateSessionToken(),
        },
        body: JSON.stringify({
          threadId,
          prompt: lastUserMsg,
          responseId,
        }),
        signal: abortController.signal,
      });

      // Refresh threads list in background so new thread/title appears in dropdown
      setTimeout(() => {
        loadThreads();
      }, 1500);

      return res;
    },
  });

  const threadListManagerRef = useRef(threadListManager);
  threadListManagerRef.current = threadListManager;

  // Auto-restore active conversation once on initial mount
  useEffect(() => {
    let mounted = true;
    loadThreads().then((data) => {
      if (!mounted || initialRestoreDoneRef.current) return;
      initialRestoreDoneRef.current = true;

      const mgr = threadListManagerRef.current;
      const savedThreadId = localStorage.getItem(ACTIVE_THREAD_STORAGE_KEY);
      if (savedThreadId && data.some((t) => t.id === savedThreadId)) {
        mgr.selectThread(savedThreadId, true);
      } else if (data.length > 0 && !mgr.selectedThreadId) {
        // Automatically select most recent conversation on fresh load
        mgr.selectThread(data[0].id, true);
        try {
          localStorage.setItem(ACTIVE_THREAD_STORAGE_KEY, data[0].id);
        } catch {
          // ignore
        }
      }
    });

    return () => {
      mounted = false;
    };
  }, [loadThreads]);

  const handleSelectThread = useCallback(
    (threadId: string) => {
      try {
        localStorage.setItem(ACTIVE_THREAD_STORAGE_KEY, threadId);
      } catch {
        // ignore
      }
      threadListManager.selectThread(threadId, true);
    },
    [threadListManager]
  );

  const handleNewChat = useCallback(() => {
    try {
      localStorage.removeItem(ACTIVE_THREAD_STORAGE_KEY);
    } catch {
      // ignore
    }
    threadListManager.switchToNewThread();
  }, [threadListManager]);

  const handleDeleteThread = useCallback(
    async (threadId: string) => {
      try {
        await deleteThreadApi(threadId);
        if (threadListManager.selectedThreadId === threadId) {
          try {
            localStorage.removeItem(ACTIVE_THREAD_STORAGE_KEY);
          } catch {
            // ignore
          }
          threadListManager.switchToNewThread();
        }
        await loadThreads();
      } catch (err) {
        console.error('Failed to delete thread:', err);
      }
    },
    [threadListManager, loadThreads]
  );

  return (
    <div className="prism-chat-workspace">
      {/* Option B: Conversations dropdown + New Chat button */}
      <ChatControls
        threads={threads}
        activeThreadId={threadListManager.selectedThreadId || null}
        onSelectThread={handleSelectThread}
        onNewChat={handleNewChat}
        onDeleteThread={handleDeleteThread}
        isLoading={loadingThreads}
      />

      {/* Main Full-Width Conversation Area */}
      <div className="prism-chat-canvas">
        {loadError && (
          <div className="prism-alert prism-alert--warning" style={{ margin: '0.75rem 1rem' }} role="alert">
            <span>⚠️ {loadError}</span>
          </div>
        )}
        <ThemeProvider mode="dark">
          <C1Chat
            threadListManager={threadListManager}
            threadManager={threadManager}
            apiUrl={`${API_BASE}/api/chat`}
            agentName="Stock Prism"
            logoUrl="/icon.png"
            formFactor="full-page"
          />
        </ThemeProvider>
      </div>
    </div>
  );
};
