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
  const initialRestoreDoneRef = useRef(false);

  // Load threads list from backend
  const loadThreads = useCallback(async () => {
    setLoadingThreads(true);
    try {
      const data = await fetchThreads();
      setThreads(data);
      return data;
    } catch (err) {
      console.warn('Could not load threads:', err);
      return [];
    } finally {
      setLoadingThreads(false);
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
      const detail = await getThreadDetail(threadId);
      return toGenUIMessages(detail.messages);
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

  // Auto-restore active conversation on initial load or refresh
  useEffect(() => {
    let mounted = true;
    loadThreads().then((data) => {
      if (!mounted || initialRestoreDoneRef.current) return;
      initialRestoreDoneRef.current = true;

      const savedThreadId = localStorage.getItem(ACTIVE_THREAD_STORAGE_KEY);
      if (savedThreadId && data.some((t) => t.id === savedThreadId)) {
        threadListManager.selectThread(savedThreadId, true);
      } else if (data.length > 0 && !threadListManager.selectedThreadId) {
        // Automatically select most recent conversation on fresh load
        threadListManager.selectThread(data[0].id, true);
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
  }, [loadThreads, threadListManager]);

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
