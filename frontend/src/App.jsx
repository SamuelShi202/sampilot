import { useEffect, useRef, useState } from 'react';
import {
  clearAuthToken,
  deleteConversation,
  deleteDocument,
  getConversation,
  isAuthenticated,
  listConversations,
  listDocuments,
  listSkills,
  listTools,
  login,
  sendChatStream,
  sendChatStreamWithAttachment,
  setOnUnauthorized,
  uploadDocument
} from './services/api';

const USER_EMAIL_KEY = 'docpilot_user_email';
const THEME_KEY = 'docpilot_theme';
const THEME_LIGHT = 'light';
const THEME_DARK = 'dark';
const FRONTEND_VERSION = '0.5.0';
const THINKING_TEXT = 'Thinking......';
const THINKING_HOLD_FRAMES = 6;
const THINKING_TICK_MS = 110;

function getInitialTheme() {
  const storedTheme = localStorage.getItem(THEME_KEY);
  if (storedTheme === THEME_DARK || storedTheme === THEME_LIGHT) {
    return storedTheme;
  }
  return THEME_LIGHT;
}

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
  const [theme, setTheme] = useState(getInitialTheme);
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
  const [attachedFile, setAttachedFile] = useState(null);
  const [isDraggingOver, setIsDraggingOver] = useState(false);
  const [openCatalogMenu, setOpenCatalogMenu] = useState(null);
  const [skills, setSkills] = useState([]);
  const [tools, setTools] = useState([]);
  const [skillsLoaded, setSkillsLoaded] = useState(false);
  const [toolsLoaded, setToolsLoaded] = useState(false);
  const [catalogLoading, setCatalogLoading] = useState(false);
  const [catalogError, setCatalogError] = useState('');
  const messagesListRef = useRef(null);
  const fileInputRef = useRef(null);
  const catalogRef = useRef(null);

  function resetToLoginState() {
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
    setAttachedFile(null);
    setDocMessage('');
    setAuthError('');
    setIsStreaming(false);
    setWaitingFirstChunk(false);
    setOpenCatalogMenu(null);
    setSkills([]);
    setTools([]);
    setSkillsLoaded(false);
    setToolsLoaded(false);
    setCatalogError('');
  }

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem(THEME_KEY, theme);
  }, [theme]);

  useEffect(() => {
    setOnUnauthorized(() => {
      resetToLoginState();
    });

    return () => {
      setOnUnauthorized(null);
    };
  }, []);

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

  useEffect(() => {
    if (!openCatalogMenu) {
      return undefined;
    }

    function handleClickOutside(event) {
      if (catalogRef.current && !catalogRef.current.contains(event.target)) {
        setOpenCatalogMenu(null);
      }
    }

    function handleEscape(event) {
      if (event.key === 'Escape') {
        setOpenCatalogMenu(null);
      }
    }

    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleEscape);

    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleEscape);
    };
  }, [openCatalogMenu]);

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
    resetToLoginState();
  }

  function handleToggleTheme() {
    setTheme((prevTheme) => (prevTheme === THEME_DARK ? THEME_LIGHT : THEME_DARK));
  }

  async function handleAsk(event) {
    event.preventDefault();
    const question = query.trim();
    if (!question && !attachedFile && isStreaming) return;
    if (!question && !attachedFile) return;

    setQuery('');
    setIsStreaming(true);
    setWaitingFirstChunk(true);

    const userMessageContent = question || `[Attached: ${attachedFile?.name}]`;
    setChatTurns((prev) => [
      ...prev,
      { role: 'user', content: userMessageContent },
      { role: 'assistant', content: '' }
    ]);

    try {
      let result;
      if (attachedFile) {
        // Use multipart streaming endpoint with attachment
        result = await sendChatStreamWithAttachment(
          question,
          conversationId || undefined,
          attachedFile,
          (delta) => {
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
          }
        );
      } else {
        // Use standard streaming endpoint
        result = await sendChatStream(question, conversationId || undefined, (delta) => {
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
      }
      
      const resolvedConversationId = result.conversation_id || conversationId;
      setConversationId(resolvedConversationId);
      setAttachedFile(null);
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

  function handleAttachmentDragOver(event) {
    event.preventDefault();
    event.stopPropagation();
    setIsDraggingOver(true);
  }

  function handleAttachmentDragLeave(event) {
    event.preventDefault();
    event.stopPropagation();
    setIsDraggingOver(false);
  }

  function handleAttachmentDrop(event) {
    event.preventDefault();
    event.stopPropagation();
    setIsDraggingOver(false);
    const files = event.dataTransfer.files;
    if (files && files.length > 0) {
      setAttachedFile(files[0]);
    }
  }

  function handleAttachmentFileInput(event) {
    const files = event.target.files;
    if (files && files.length > 0) {
      setAttachedFile(files[0]);
    }
    event.target.value = '';
  }

  function handleAttachBtnClick() {
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
      fileInputRef.current.click();
    }
  }

  function handleRemoveAttachment() {
    setAttachedFile(null);
  }

  async function handleToggleCatalogMenu(menu) {
    if (openCatalogMenu === menu) {
      setOpenCatalogMenu(null);
      return;
    }

    setOpenCatalogMenu(menu);
    setCatalogError('');

    const alreadyLoaded = menu === 'skills' ? skillsLoaded : toolsLoaded;
    if (alreadyLoaded) {
      return;
    }

    setCatalogLoading(true);
    try {
      if (menu === 'skills') {
        const rows = await listSkills();
        setSkills(Array.isArray(rows) ? rows : []);
        setSkillsLoaded(true);
      } else {
        const rows = await listTools();
        setTools(Array.isArray(rows) ? rows : []);
        setToolsLoaded(true);
      }
    } catch (error) {
      setCatalogError(error?.message || `Failed to load ${menu}.`);
    } finally {
      setCatalogLoading(false);
    }
  }

  function handleSelectCatalogItem(name) {
    const token = `@${name}`;
    setQuery((prev) => {
      const needsSpace = prev && !prev.endsWith(' ') && !prev.endsWith('\n');
      return `${prev}${needsSpace ? ' ' : ''}${token} `;
    });
    setOpenCatalogMenu(null);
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

    if (!event.shiftKey) {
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
          <p>Sign in to access SamPilot chat.</p>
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
          <div className="composer-input-area">
            <div
              className={`composer-input-wrapper${isDraggingOver ? ' dragging-over' : ''}`}
              onDragOver={handleAttachmentDragOver}
              onDragLeave={handleAttachmentDragLeave}
              onDrop={handleAttachmentDrop}
            >
              <textarea
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                onKeyDown={handleComposerKeyDown}
                placeholder="Message SamPilot or drag your PDF document (Enter to send, Shift+Enter for newline)"
              />
              <button
                type="button"
                className="composer-attach-btn"
                title="Attach file"
                onClick={handleAttachBtnClick}
                aria-label="Attach file"
              >
                📎
              </button>
              <div className="composer-tools-bar" ref={catalogRef}>
                <button
                  type="button"
                  className={`composer-menu-btn${openCatalogMenu === 'skills' ? ' active' : ''}`}
                  onClick={() => handleToggleCatalogMenu('skills')}
                  aria-haspopup="listbox"
                  aria-expanded={openCatalogMenu === 'skills'}
                >
                  Skills
                </button>
                <button
                  type="button"
                  className={`composer-menu-btn${openCatalogMenu === 'tools' ? ' active' : ''}`}
                  onClick={() => handleToggleCatalogMenu('tools')}
                  aria-haspopup="listbox"
                  aria-expanded={openCatalogMenu === 'tools'}
                >
                  Tools
                </button>
                {openCatalogMenu && (
                  <div className="composer-popover" role="listbox">
                    {catalogLoading ? (
                      <div className="composer-popover-status">Loading...</div>
                    ) : catalogError ? (
                      <div className="composer-popover-status error">{catalogError}</div>
                    ) : (openCatalogMenu === 'skills' ? skills : tools).length === 0 ? (
                      <div className="composer-popover-status">No {openCatalogMenu} available.</div>
                    ) : (
                      (openCatalogMenu === 'skills' ? skills : tools).map((item) => (
                        <button
                          type="button"
                          key={item.name}
                          className="composer-popover-item"
                          onClick={() => handleSelectCatalogItem(item.name)}
                          role="option"
                        >
                          <span className="composer-popover-name">{item.name}</span>
                          {item.description ? (
                            <span className="composer-popover-desc">{item.description}</span>
                          ) : null}
                        </button>
                      ))
                    )}
                  </div>
                )}
              </div>
              <input
                ref={fileInputRef}
                type="file"
                onChange={handleAttachmentFileInput}
                style={{ display: 'none' }}
              />
            </div>
            {attachedFile && (
              <div className="composer-attachment-chip">
                <span>{attachedFile.name}</span>
                <button
                  type="button"
                  onClick={handleRemoveAttachment}
                  title="Remove attachment"
                  className="chip-remove-btn"
                >
                  ✕
                </button>
              </div>
            )}
          </div>
          <button type="submit" disabled={isStreaming || (!query.trim() && !attachedFile)}>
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
            <button
              type="button"
              className="theme-toggle-btn"
              onClick={handleToggleTheme}
              aria-label={theme === THEME_DARK ? 'Switch to light theme' : 'Switch to dark theme'}
              title={theme === THEME_DARK ? 'Switch to light theme' : 'Switch to dark theme'}
            >
              {theme === THEME_DARK ? (
                <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                  <path d="M12 4a1 1 0 0 1 1 1v1a1 1 0 1 1-2 0V5a1 1 0 0 1 1-1Zm0 13a5 5 0 1 0 0-10 5 5 0 0 0 0 10Zm0 3a1 1 0 0 1 1 1v1a1 1 0 1 1-2 0v-1a1 1 0 0 1 1-1Zm8-9a1 1 0 0 1 1 1 1 1 0 0 1-1 1h-1a1 1 0 1 1 0-2h1ZM5 12a1 1 0 0 1-1 1H3a1 1 0 1 1 0-2h1a1 1 0 0 1 1 1Zm11.07 4.66a1 1 0 0 1 1.41 0l.71.7a1 1 0 0 1-1.41 1.42l-.7-.71a1 1 0 0 1-.01-1.41ZM7.93 7.34a1 1 0 0 1 1.41 0 1 1 0 0 1 0 1.41l-.71.71a1 1 0 0 1-1.41-1.42l.71-.7Zm9.9-1.41a1 1 0 0 1 0 1.41l-.7.71a1 1 0 0 1-1.42-1.41l.71-.71a1 1 0 0 1 1.41 0ZM8.64 15.96a1 1 0 1 1 1.41 1.42l-.71.7a1 1 0 0 1-1.41-1.41l.71-.71Z" />
                </svg>
              ) : (
                <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                  <path d="M20 14.4A8 8 0 0 1 9.6 4 8.5 8.5 0 1 0 20 14.4Z" />
                </svg>
              )}
            </button>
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
