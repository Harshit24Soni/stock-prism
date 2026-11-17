import { getOrCreateSessionToken } from './session';

const API_BASE = import.meta.env.VITE_API_URL
  ? import.meta.env.VITE_API_URL.replace(/\/api\/chat\/?$/, '')
  : 'http://localhost:8000';

export interface ThreadSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface ThreadListResponse {
  threads: ThreadSummary[];
}

export interface MessageResponse {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  metadata_json?: string | null;
  status: 'streaming' | 'completed' | 'interrupted' | 'error';
  created_at: string;
}

export interface ThreadDetailResponse {
  thread_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: MessageResponse[];
}

function getHeaders(): Record<string, string> {
  return {
    'Content-Type': 'application/json',
    'X-Session-Token': getOrCreateSessionToken(),
  };
}

export async function fetchThreads(): Promise<ThreadSummary[]> {
  const res = await fetch(`${API_BASE}/api/threads`, {
    method: 'GET',
    headers: getHeaders(),
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch threads: ${res.statusText}`);
  }
  const data: ThreadListResponse = await res.json();
  return data.threads;
}

export async function createThread(title?: string, id?: string): Promise<ThreadSummary> {
  const res = await fetch(`${API_BASE}/api/threads`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify({ title: title || 'New Conversation', id }),
  });
  if (!res.ok) {
    throw new Error(`Failed to create thread: ${res.statusText}`);
  }
  return res.json();
}

export async function getThreadDetail(threadId: string): Promise<ThreadDetailResponse> {
  const res = await fetch(`${API_BASE}/api/threads/${encodeURIComponent(threadId)}`, {
    method: 'GET',
    headers: getHeaders(),
  });
  if (!res.ok) {
    throw new Error(`Failed to load thread detail: ${res.statusText}`);
  }
  return res.json();
}

export async function renameThread(threadId: string, title: string): Promise<ThreadSummary> {
  const res = await fetch(`${API_BASE}/api/threads/${encodeURIComponent(threadId)}`, {
    method: 'PATCH',
    headers: getHeaders(),
    body: JSON.stringify({ title }),
  });
  if (!res.ok) {
    throw new Error(`Failed to rename thread: ${res.statusText}`);
  }
  return res.json();
}

export async function deleteThread(threadId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/api/threads/${encodeURIComponent(threadId)}`, {
    method: 'DELETE',
    headers: getHeaders(),
  });
  if (!res.ok) {
    throw new Error(`Failed to delete thread: ${res.statusText}`);
  }
}
