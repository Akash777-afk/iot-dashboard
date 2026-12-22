import { useEffect, useRef, useState, type FormEvent, type SVGProps } from 'react';
import { useNavigate } from 'react-router-dom';
import { answer, SUGGESTED_QUESTIONS, type BotAction, type BotReply } from './assistant';
import styles from './Chatbot.module.css';

type IconProps = SVGProps<SVGSVGElement>;

function CloseIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true" {...props}>
      <path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

function BotIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true" {...props}>
      <rect x="4.5" y="7.5" width="15" height="11" rx="3.5" stroke="currentColor" strokeWidth="1.6" />
      <path d="M12 4v3.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      <circle cx="12" cy="3.6" r="1.2" fill="currentColor" />
      <circle cx="9.3" cy="12.6" r="1.3" fill="currentColor" />
      <circle cx="14.7" cy="12.6" r="1.3" fill="currentColor" />
      <path d="M2.5 12v3M21.5 12v3" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}

function SendIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true" {...props}>
      <path d="M5 12h12M12.5 6.5 18 12l-5.5 5.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function ResetIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true" {...props}>
      <path d="M4.5 12a7.5 7.5 0 1 0 2.2-5.3M4.5 4.5v3.7h3.7" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

interface Message extends BotReply {
  id: number;
  from: 'bot' | 'user';
  /** Show the suggestion chips under this message. */
  suggestions?: boolean;
}

const WELCOME: Omit<Message, 'id'> = {
  from: 'bot',
  text: "Hi! I'm your Dashboard Assistant. Ask me about your devices: counts, health, cities, customers, cell towers or applet updates.",
  suggestions: true,
};

// Brief pause so the typing animation reads as a reply arriving, not a flash.
const REPLY_DELAY_MS = 550;

let nextId = 1;

/**
 * Floating chat button + panel. Rendered once in App (outside the routes), so the conversation
 * survives moving between pages.
 */
export function Chatbot() {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [hasOpened, setHasOpened] = useState(false);
  const [messages, setMessages] = useState<Message[]>(() => [{ ...WELCOME, id: nextId++ }]);
  const [input, setInput] = useState('');
  const [typing, setTyping] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const replyTimer = useRef<number | null>(null);

  // Keep the newest message in view.
  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
  }, [messages, typing]);

  // Focus the input when the panel opens; Escape closes it.
  useEffect(() => {
    if (!open) return;
    const t = window.setTimeout(() => inputRef.current?.focus(), 180);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.clearTimeout(t);
      window.removeEventListener('keydown', onKey);
    };
  }, [open]);

  useEffect(() => () => {
    if (replyTimer.current) window.clearTimeout(replyTimer.current);
  }, []);

  const toggle = () => {
    setOpen((v) => !v);
    setHasOpened(true);
  };

  const ask = (question: string) => {
    const text = question.trim();
    if (!text || typing) return;
    setMessages((m) => [...m, { id: nextId++, from: 'user', text }]);
    setInput('');
    setTyping(true);
    replyTimer.current = window.setTimeout(() => {
      let reply: BotReply;
      try {
        reply = answer(text);
      } catch (err) {
        console.error('Assistant failed to answer', err);
        reply = { text: 'Something went wrong while working that out. Please try asking another way.' };
      }
      const isFallback = reply.items === SUGGESTED_QUESTIONS;
      setMessages((m) => [
        ...m,
        { id: nextId++, from: 'bot', ...reply, items: isFallback ? undefined : reply.items, suggestions: isFallback },
      ]);
      setTyping(false);
    }, REPLY_DELAY_MS);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    ask(input);
  };

  const handleAction = (action: BotAction) => {
    navigate(action.to, { state: action.state });
  };

  const clearChat = () => {
    if (replyTimer.current) window.clearTimeout(replyTimer.current);
    setTyping(false);
    setMessages([{ ...WELCOME, id: nextId++ }]);
    inputRef.current?.focus();
  };

  return (
    <>
      <div
        id="dashboard-assistant"
        className={`${styles.panel} ${open ? styles.panelOpen : ''}`}
        role="dialog"
        aria-label="Dashboard Assistant"
        aria-hidden={!open}
      >
        <div className={styles.panelHeader}>
          <span className={styles.avatar}>
            <BotIcon className={styles.avatarIcon} />
          </span>
          <div className={styles.headerText}>
            <h2 className={styles.title}>Dashboard Assistant</h2>
            <p className={styles.subtitle}>
              <span className={styles.liveDot} aria-hidden="true" />
              Answers from your live device data
            </p>
          </div>
          <button type="button" className={styles.headerButton} onClick={clearChat} title="Clear chat" aria-label="Clear chat" tabIndex={open ? 0 : -1}>
            <ResetIcon className={styles.headerButtonIcon} />
          </button>
          <button type="button" className={styles.headerButton} onClick={() => setOpen(false)} title="Close" aria-label="Close chat" tabIndex={open ? 0 : -1}>
            <CloseIcon className={styles.headerButtonIcon} />
          </button>
        </div>

        <div className={styles.messages} ref={listRef} aria-live="polite">
          {messages.map((m) => (
            <div key={m.id} className={`${styles.row} ${m.from === 'user' ? styles.rowUser : styles.rowBot}`}>
              <div className={`${styles.bubble} ${m.from === 'user' ? styles.bubbleUser : styles.bubbleBot}`}>
                <p className={styles.bubbleText}>{m.text}</p>
                {m.items &&
                  (m.ordered ? (
                    <ol className={styles.items}>
                      {m.items.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ol>
                  ) : (
                    <ul className={styles.items}>
                      {m.items.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  ))}
                {m.actions && (
                  <div className={styles.actions}>
                    {m.actions.map((a) => (
                      <button key={a.label} type="button" className={styles.actionButton} onClick={() => handleAction(a)} tabIndex={open ? 0 : -1}>
                        {a.label} →
                      </button>
                    ))}
                  </div>
                )}
              </div>
              {m.suggestions && (
                <div className={styles.suggestions}>
                  {SUGGESTED_QUESTIONS.map((s, i) => (
                    <button
                      key={s}
                      type="button"
                      className={styles.chip}
                      style={{ animationDelay: `${120 + i * 60}ms` }}
                      onClick={() => ask(s)}
                      disabled={typing}
                      tabIndex={open ? 0 : -1}
                    >
                      {s}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))}
          {typing && (
            <div className={`${styles.row} ${styles.rowBot}`}>
              <div className={`${styles.bubble} ${styles.bubbleBot} ${styles.typing}`} aria-label="Assistant is typing">
                <span />
                <span />
                <span />
              </div>
            </div>
          )}
        </div>

        <form className={styles.inputRow} onSubmit={handleSubmit}>
          <input
            ref={inputRef}
            id="assistant-input"
            className={styles.input}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about your devices…"
            aria-label="Ask the assistant a question"
            autoComplete="off"
            maxLength={300}
            tabIndex={open ? 0 : -1}
          />
          <button type="submit" className={styles.sendButton} disabled={!input.trim() || typing} aria-label="Send" tabIndex={open ? 0 : -1}>
            <SendIcon className={styles.sendIcon} />
          </button>
        </form>
      </div>

      <button
        type="button"
        className={`${styles.fab} ${open ? styles.fabOpen : ''} ${hasOpened ? '' : styles.fabAttention}`}
        onClick={toggle}
        aria-expanded={open}
        aria-controls="dashboard-assistant"
        aria-label={open ? 'Close Dashboard Assistant' : 'Open Dashboard Assistant'}
        title={open ? 'Close assistant' : 'Ask the Dashboard Assistant'}
      >
        <BotIcon className={`${styles.fabIcon} ${styles.fabIconChat}`} />
        <CloseIcon className={`${styles.fabIcon} ${styles.fabIconClose}`} />
      </button>
    </>
  );
}
