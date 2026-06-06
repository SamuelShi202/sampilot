import { useEffect, useRef, useState } from 'react';
import {
  clearAuthToken,
  deleteConversation,
  deleteDocument,
  getConversation,
  isAuthenticated,
  listConversations,
  listDocuments,
  login,
  sendChatStream,
  uploadDocument
} from './services/api';

const USER_EMAIL_KEY = 'docpilot_user_email';
const FRONTEND_VERSION = '0.1.0';
const THINKING_TEXT = 'Thinking......';
const THINKING_HOLD_FRAMES = 6;
const THINKING_TICK_MS = 110;

function ThinkingTypewriter() {
  const cycleLength = THINKING_TEXT.length + THINKING_HOLD_FRAMES + 1;
  const [step, setStep] = useState(1);

  const visibleCount = step <= THINKING_TEXT.length
    ? step
    : step === cycleLength - 1
      ? 0
      : THINKING_TEXT.length;

  useEffect(() => {
    const intervalId = setInterval(() => {
      setStep((prev) => (prev + 1) % cycleLength);
    }, THINKING_TICK_MS);

    return () => clearInterval(intervalId);
  }, [cycleLength]);

  return (
    <span className="thinking" aria-label="Assistant is thinking">
      {THINKING_TEXT.slice(0, visibleCount)}
    </span>
  );
}

export default function App() {
  const [authed, setAuthed] = useState(isAuthenticated());
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [currentUser, setCurrentUser] = useState(localStorage.getItem(USER_EMAIL_KEY) || '');
  const [activePage, setActivePage] = useState('chat');
  const [showAbout, setShowAbout] = useState(false);
  const [authError, setAuthError] = useState('');
  const [query, setQuery] = useState('');
  const [conversationId, setConversationId] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [waitingFirstChunk, setWaitingFirstChunk] = useState(false);
  const [chatTurns, setChatTurns] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [selectedFile, setSelectedFile] = useState(null);
  const [docMessage, setDocMessage] = useState('');
  const messagesListRef = useRef(null);

  useEffect(() => {
    if (!authed) {
      return;
    }

    listDocuments()
      .then((rows) => setDocuments(rows))
      .catch(() => setDocuments([]));

    listConversations()
      .then((rows) => setConversations(rows))
      .catch(() => setConversations([]));
  }, [authed]);

  useEffect(() => {
    if (!messagesListRef.current) {
      return;
    }
    messagesListRef.current.scrollTop = messagesListRef.current.scrollHeight;
  }, [chatTurns, isStreaming, activePage]);

  async function handleLogin(event) {
    event.preventDefault();
    setAuthError('');
    if (!email.trim() || !password) {
      setAuthError('Email and password are required.');
      return;
    }
    try {
      await login(email, password);
      localStorage.setItem(USER_EMAIL_KEY, email);
      setCurrentUser(email);
      setAuthed(true);
      setActivePage('chat');
    } catch (error) {
      setAuthError(error?.message || 'Authentication failed.');
    }
  }

  function handleLogout() {
    clearAuthToken();
    localStorage.removeItem(USER_EMAIL_KEY);
    setAuthed(false);
    setActivePage('chat');
    setCurrentUser('');
    setShowAbout(false);
    setConversationId('');
    setChatTurns([]);
    setConversations([]);
    setDocuments([]);
    setSelectedFile(null);
    setDocMessage('');
    setIsStreaming(false);
  }

  async function handleAsk(event) {
    event.preventDefault();
    const question = query.trim();
    if (!question || isStreaming) return;

    setQuery('');
    setIsStreaming(true);
    setWaitingFirstChunk(true);

    setChatTurns((prev) => [
      ...prev,
      { role: 'user', content: question },
      { role: 'assistant', content: '' }
    ]);

    try {
      const result = await sendChatStream(question, conversationId || undefined, (delta) => {
        setWaitingFirstChunk(false);
        setChatTurns((prev) => {
          if (!prev.length) return prev;
          const updated = [...prev];
          const lastIndex = updated.length - 1;
          const last = updated[lastIndex];
          if (last.role !== 'assistant') return prev;
          updated[lastIndex] = {
            ...last,
            content: `${last.content}${delta}`
          };
          return updated;
        });
      });
      const resolvedConversationId = result.conversation_id || conversationId;
      setConversationId(resolvedConversationId);
      const rows = await listConversations();
      setConversations(rows);
    } catch (error) {
      setWaitingFirstChunk(false);
      setChatTurns((prev) => {
        if (!prev.length) return prev;
        const updated = [...prev];
        const lastIndex = updated.length - 1;
        const last = updated[lastIndex];
        if (last.role !== 'assistant') {
          updated.push({ role: 'assistant', content: 'Request failed. Please try again.' });
          return updated;
        }
        updated[lastIndex] = {
          ...last,
          content: error.message || 'Request failed. Please try again.'
        };
        return updated;
      });
    } finally {
      setIsStreaming(false);
      setWaitingFirstChunk(false);
    }
  }

  async function handleUploadDocument(event) {
    event.preventDefault();
    if (!selectedFile) {
      setDocMessage('Please select a file first.');
      return;
    }
    try {
      await uploadDocument(selectedFile);
      const rows = await listDocuments();
      setDocuments(rows);
      setSelectedFile(null);
      setDocMessage('Upload and indexing completed.');
    } catch (error) {
      setDocMessage(error.message || 'Upload failed.');
    }
  }

  async function handleDeleteDocument(documentId) {
    try {
      await deleteDocument(documentId);
      const rows = await listDocuments();
      setDocuments(rows);
      setDocMessage('Document deleted.');
    } catch (error) {
      setDocMessage('Delete failed.');
    }
  }

  function handleNewSession() {
    if (isStreaming) {
      return;
    }
    setConversationId('');
    setChatTurns([]);
    setWaitingFirstChunk(false);
    setQuery('');
    setActivePage('chat');
  }

  async function handleOpenConversation(targetConversationId) {
    if (!targetConversationId || isStreaming) {
      return;
    }
    try {
      const conversation = await getConversation(targetConversationId);
      const turns = (conversation.messages || []).map((item) => ({
        role: item.role,
        content: item.content
      }));
      setConversationId(targetConversationId);
      setChatTurns(turns);
      setActivePage('chat');
      setWaitingFirstChunk(false);
    } catch (error) {
      setDocMessage(error.message || 'Failed to open session.');
    }
  }

  async function handleDeleteConversation(targetConversationId) {
    if (!targetConversationId || isStreaming) {
      return;
    }
    try {
      await deleteConversation(targetConversationId);
      const rows = await listConversations();
      setConversations(rows);

      if (conversationId === targetConversationId) {
        setConversationId('');
        setChatTurns([]);
        setWaitingFirstChunk(false);
      }
    } catch (error) {
      setDocMessage(error.message || 'Failed to delete session.');
    }
  }

  function handleComposerKeyDown(event) {
    if (event.key !== 'Enter') {
      return;
    }

    if (!event.ctrlKey) {
      event.preventDefault();
      handleAsk(event);
      return;
    }

    event.preventDefault();
    const textarea = event.currentTarget;
    const { selectionStart, selectionEnd, value } = textarea;
    const nextValue = `${value.slice(0, selectionStart)}\n${value.slice(selectionEnd)}`;
    setQuery(nextValue);

    requestAnimationFrame(() => {
      const caretPos = selectionStart + 1;
      textarea.selectionStart = caretPos;
      textarea.selectionEnd = caretPos;
    });
  }

  if (!authed) {
    return (
      <div className="auth-shell">
        <div className="auth-card">
          <h1>SamPilot Login</h1>
          <p>Sign in to access document chat.</p>
          <form onSubmit={handleLogin} className="auth-form">
            <label>
              Email
              <input
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                required
              />
            </label>
            <label>
              Password
              <input
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                required
              />
            </label>
            <button type="submit">Login</button>
          </form>
          {authError ? <p className="auth-error">{authError}</p> : null}
        </div>
      </div>
    );
  }

  function renderDocumentsPage() {
    return (
      <section className="answer-block">
        <h2>Documents Management</h2>
        <form className="upload-form" onSubmit={handleUploadDocument}>
          <input type="file" onChange={(event) => setSelectedFile(event.target.files?.[0] || null)} />
          <button type="submit">Upload</button>
        </form>
        {docMessage ? <p className="doc-message">{docMessage}</p> : null}

        <div className="doc-table-wrap">
          <table className="doc-table">
            <thead>
              <tr>
                <th>Filename</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {documents.map((doc) => (
                <tr key={doc.document_id}>
                  <td>{doc.filename}</td>
                  <td>{doc.status}</td>
                  <td>
                    <button type="button" onClick={() => handleDeleteDocument(doc.document_id)}>
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    );
  }

  function renderChatPage() {
    return (
      <section className="chatgpt-shell">
        <header className="chatgpt-header">
          <h1>SamPilot Chat</h1>
          <button
            type="button"
            className="new-session-icon-btn"
            onClick={handleNewSession}
            disabled={isStreaming}
            aria-label="New Session"
          >
            <span className="new-session-pen" aria-hidden="true">✎</span>
            <span className="new-session-tip" aria-hidden="true">New Session</span>
          </button>
        </header>

        <div className="messages-list" ref={messagesListRef}>
          {chatTurns.length === 0 ? (
            <div className="message assistant">Ask anything to get started.</div>
          ) : (
            chatTurns.map((msg, idx) => (
              <div key={`${idx}-${msg.role}`} className={`message ${msg.role}`}>
                {msg.role === 'assistant' && idx === chatTurns.length - 1 && isStreaming && waitingFirstChunk
                  ? <ThinkingTypewriter />
                  : msg.content}
              </div>
            ))
          )}
        </div>

        <form onSubmit={handleAsk} className="composer">
          <textarea
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={handleComposerKeyDown}
            placeholder="Message SamPilot (Enter to send, Ctrl+Enter for newline)"
          />
          <button type="submit" disabled={isStreaming}>
            {isStreaming ? 'Streaming...' : 'Send'}
          </button>
        </form>
      </section>
    );
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <h2>SamPilot</h2>

        <h3>Menu</h3>
        <ul className="menu-list">
          <li>
            <button
              type="button"
              className={`nav-item ${activePage === 'documents' ? 'active' : ''}`}
              onClick={() => setActivePage('documents')}
            >
              Documents Management
            </button>
          </li>
          <li>
            <button
              type="button"
              className={`nav-item ${activePage === 'chat' ? 'active' : ''}`}
              onClick={() => setActivePage('chat')}
            >
              Chat
            </button>
          </li>
        </ul>

        <h3>Sessions</h3>
        <ul className="sessions-list">
          {conversations.map((item) => (
            <li key={item.conversation_id} className="session-row">
              <button
                type="button"
                className={`conversation-item ${conversationId === item.conversation_id ? 'active' : ''}`}
                onClick={() => handleOpenConversation(item.conversation_id)}
                disabled={isStreaming}
                title={item.title || item.conversation_id}
              >
                {item.title || item.conversation_id}
              </button>
              <button
                type="button"
                className="session-delete"
                onClick={() => handleDeleteConversation(item.conversation_id)}
                disabled={isStreaming}
                title="Delete session"
                aria-label="Delete session"
              >
                X
              </button>
            </li>
          ))}
        </ul>
      </aside>

      <main className="chat-panel">
        <div className="top-bar">
          <div className="top-bar-left">
            <strong>User:</strong>
            <span>{currentUser || email}</span>
          </div>
          <div className="top-bar-right">
            <button type="button" onClick={() => setShowAbout(true)}>
              About
            </button>
            <button type="button" onClick={handleLogout}>
              Logout
            </button>
          </div>
        </div>

        {activePage === 'documents' ? renderDocumentsPage() : renderChatPage()}

        {showAbout ? (
          <div className="modal-backdrop" onClick={() => setShowAbout(false)}>
            <div className="modal-card" onClick={(event) => event.stopPropagation()}>
              <h3>About SamPilot Frontend</h3>
              <p>Frontend Version: {FRONTEND_VERSION}</p>
              <button type="button" onClick={() => setShowAbout(false)}>
                Close
              </button>
            </div>
          </div>
        ) : null}
      </main>
    </div>
  );
}
