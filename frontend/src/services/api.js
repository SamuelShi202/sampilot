const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/$/, '');
const LOCALHOST_API_BASE_URL = 'http://localhost:8000';
const TOKEN_KEY = 'docpilot_token';
let onUnauthorized = null;

function resolveApiBaseUrl() {
  if (typeof window !== 'undefined' && window.location?.hostname === 'localhost') {
    return LOCALHOST_API_BASE_URL;
  }
  return API_BASE_URL;
}

function buildApiUrl(path) {
  const baseUrl = resolveApiBaseUrl();
  return baseUrl ? `${baseUrl}${path}` : path;
}

let authToken = localStorage.getItem(TOKEN_KEY) || '';

export function isAuthenticated() {
  return Boolean(authToken);
}

export function setAuthToken(token) {
  authToken = token;
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearAuthToken() {
  authToken = '';
  localStorage.removeItem(TOKEN_KEY);
}

export function setOnUnauthorized(handler) {
  onUnauthorized = typeof handler === 'function' ? handler : null;
}

function handleUnauthorized(response) {
  if (response.status !== 401) {
    return false;
  }
  clearAuthToken();
  onUnauthorized?.();
  return true;
}

async function request(path, options = {}) {
  const headers = {
    ...(options.headers || {})
  };

  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  }

  let response;
  const url = buildApiUrl(path);
  try {
    response = await fetch(url, {
      headers,
      ...options
    });
  } catch (error) {
    throw new Error(`Network error calling ${url}: ${error?.message || 'request failed'}`);
  }

  if (!response.ok) {
    if (handleUnauthorized(response)) {
      throw new Error('Authentication required. Please login again.');
    }

    let message = `Request failed: ${response.status}`;
    const responseText = await response.text();
    if (responseText) {
      try {
        const payload = JSON.parse(responseText);
        message = payload?.detail || payload?.error?.message || responseText;
      } catch {
        message = responseText;
      }
    }
    throw new Error(message);
  }

  return response.json();
}

export async function healthCheck() {
  return request('/api/v1/health/live');
}

export async function listSkills() {
  return request('/api/v1/skills');
}

export async function listTools() {
  return request('/api/v1/tools');
}

export async function sendChat(query, conversationId) {
  return request('/api/v1/chat/query', {
    method: 'POST',
    body: JSON.stringify({ query, conversation_id: conversationId || null })
  });
}

export async function sendChatStream(query, conversationId, onChunk) {
  const params = new URLSearchParams({ query });
  if (conversationId) {
    params.set('conversation_id', conversationId);
  }

  const headers = {};
  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  }

  const url = `${buildApiUrl('/api/v1/chat/stream')}?${params.toString()}`;
  const response = await fetch(url, {
    method: 'GET',
    headers
  });

  if (!response.ok || !response.body) {
    if (handleUnauthorized(response)) {
      throw new Error('Authentication required. Please login again.');
    }
    const text = await response.text();
    throw new Error(text || `Request failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let conversationIdResult = conversationId || '';
  let citations = [];

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() || '';

    for (const line of lines) {
      if (!line.trim()) continue;
      const event = JSON.parse(line);
      if (event.type === 'meta') {
        conversationIdResult = event.conversation_id || conversationIdResult;
      } else if (event.type === 'chunk') {
        onChunk?.(event.delta || '');
      } else if (event.type === 'done') {
        conversationIdResult = event.conversation_id || conversationIdResult;
        citations = event.citations || [];
      }
    }
  }

  return {
    conversation_id: conversationIdResult,
    citations
  };
}

export async function sendChatStreamWithAttachment(query, conversationId, file, onChunk) {
  const formData = new FormData();
  formData.append('query', query);
  if (conversationId) {
    formData.append('conversation_id', conversationId);
  }
  if (file) {
    formData.append('file', file);
  }

  const headers = {};
  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  }

  const url = buildApiUrl('/api/v1/chat/stream-with-attachment');
  const response = await fetch(url, {
    method: 'POST',
    headers,
    body: formData
  });

  if (!response.ok || !response.body) {
    if (handleUnauthorized(response)) {
      throw new Error('Authentication required. Please login again.');
    }
    const text = await response.text();
    throw new Error(text || `Request failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let conversationIdResult = conversationId || '';
  let citations = [];

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() || '';

    for (const line of lines) {
      if (!line.trim()) continue;
      const event = JSON.parse(line);
      if (event.type === 'meta') {
        conversationIdResult = event.conversation_id || conversationIdResult;
      } else if (event.type === 'chunk') {
        onChunk?.(event.delta || '');
      } else if (event.type === 'done') {
        conversationIdResult = event.conversation_id || conversationIdResult;
        citations = event.citations || [];
      }
    }
  }

  return {
    conversation_id: conversationIdResult,
    citations
  };
}

export async function listConversations() {
  return request('/api/v1/conversations');
}

export async function login(email, password) {
  const result = await request('/api/v1/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password })
  });
  setAuthToken(result.access_token);
  return result;
}

export async function register(email, password) {
  const result = await request('/api/v1/auth/register', {
    method: 'POST',
    body: JSON.stringify({ email, password })
  });
  setAuthToken(result.access_token);
  return result;
}

export async function uploadDocument(file) {
  const formData = new FormData();
  formData.append('file', file);
  return request('/api/v1/documents/upload', {
    method: 'POST',
    body: formData
  });
}

export async function listDocuments() {
  return request('/api/v1/documents');
}

export async function deleteDocument(documentId) {
  return request(`/api/v1/documents/${documentId}`, {
    method: 'DELETE'
  });
}

export async function reindexDocument(documentId) {
  return request(`/api/v1/documents/${documentId}/reindex`, {
    method: 'POST'
  });
}

export async function getConversation(conversationId) {
  return request(`/api/v1/conversations/${conversationId}`);
}

export async function deleteConversation(conversationId) {
  return request(`/api/v1/conversations/${conversationId}`, {
    method: 'DELETE'
  });
}
