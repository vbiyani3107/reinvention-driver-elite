import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { runAction } from "../actions";
import Card from "../components/Card";
import { LogoMark } from "../components/Logo";

const SELLER_CHIPS = ["Will this pass?", "Fix the phasing", "Why was v1 rejected?", "Submit it"];
const QE_CHIPS = ["Check Q-2025-00002", "Check Q-2025-00027", "help"];

export default function ChatPanel({ user, quoteId, onCard, readOnly = false }) {
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [context, setContext] = useState(quoteId);
  const lastId = useRef(0);
  const log = useRef(null);

  useEffect(() => setContext(quoteId), [quoteId]);

  const add = (items) => {
    const fresh = items.filter((m) => m.id == null || m.id > lastId.current);
    fresh.forEach((m) => { if (m.id != null) lastId.current = Math.max(lastId.current, m.id); });
    if (fresh.length) setMessages((prev) => [...prev, ...fresh]);
    const card = [...fresh].reverse().find((m) => m.card?.quote_id)?.card;
    if (card) { setContext(card.quote_id); onCard(card); }
  };

  // Nudges: the assistant speaks first when something changes.
  useEffect(() => {
    const timer = setInterval(() => api.messages(user, lastId.current).then(add).catch(() => {}), 2000);
    return () => clearInterval(timer);
  }, [user]);

  useEffect(() => { log.current?.scrollTo(0, log.current.scrollHeight); }, [messages]);

  const send = async (e) => {
    e.preventDefault();
    if (!text.trim() || busy) return;
    setBusy(true);
    try { add(await api.chat(user, text, context)); setText(""); }
    catch (err) { add([{ id: null, role: "assistant", text: err.message }]); }
    finally { setBusy(false); }
  };

  // Pasted meeting notes need their line breaks: Enter sends, Shift+Enter starts a new line.
  const onKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) send(e);
  };

  const act = async (action) => {
    setBusy(true);
    try {
      if (action.kind === "say") { add(await api.chat(user, action.message, context)); return true; }
      const card = await runAction(user, { ...action, channel: "chat" });
      add([{ id: null, role: "assistant", text: card.text || "", card }]);
      return true;
    } catch (err) {
      add([{ id: null, role: "assistant", text: err.message }]);
      return false;
    } finally { setBusy(false); }
  };

  return (
    <aside className="chat">
      <div className="chat-head">
        <LogoMark size={34} />
        <div>
          <div className="chat-title">Deal Assistant</div>
          <div className="chat-sub">in Microsoft Teams · {busy ? "thinking…" : "ready"}</div>
        </div>
      </div>
      <div className="chat-log" ref={log}>
        {messages.length === 0 && (
          <div className="chat-empty">
            {readOnly ? (
              <p>Hi! This is a read-only sign-in: I can open and pre-check any quote and explain a rejection, but I can't change anything.</p>
            ) : (
              <p>Hi! I check your quotes before they go to approval, fix what I can and explain the rest.</p>
            )}
            <p className="muted">Try one of these:</p>
            <div className="chips">
              {(readOnly ? QE_CHIPS : SELLER_CHIPS).map((s) => (
                <button key={s} className="chip" disabled={busy} onClick={() => act({ kind: "say", message: s })}>{s}</button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) => (
          <div key={m.id ?? `local-${i}`} className={`msg ${m.role}`}>
            {m.role === "assistant" && <span className="bot"><LogoMark size={26} /></span>}
            <div className="bubble">
              {m.text && <div className="text">{m.text}</div>}
              {m.role === "assistant" && <Card card={m.card} onAction={act} busy={busy} readOnly={readOnly} />}
            </div>
          </div>
        ))}
        {busy && <div className="msg assistant"><span className="bot"><LogoMark size={26} /></span><div className="typing"><i /><i /><i /></div></div>}
      </div>
      <form onSubmit={send}>
        <textarea rows={3} aria-label="Message" value={text} onChange={(e) => setText(e.target.value)} onKeyDown={onKeyDown}
          placeholder={readOnly ? (context ? `About ${context}…` : "Ask about any quote, for example check Q-2025-00002…")
            : context ? `About ${context}, or paste meeting notes…` : "Ask about a deal, or paste meeting notes…"} />
        <button className="primary" disabled={busy}>Send</button>
      </form>
    </aside>
  );
}
