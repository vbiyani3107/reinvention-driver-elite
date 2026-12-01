import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { runAction } from "../actions";
import Card from "../components/Card";

export default function ChatPanel({ user, quoteId, onCard }) {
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
    if (!text.trim()) return;
    setBusy(true);
    try { add(await api.chat(user, text, context)); setText(""); }
    catch (err) { add([{ id: null, role: "assistant", text: err.message }]); }
    finally { setBusy(false); }
  };

  const act = async (action) => {
    setBusy(true);
    try {
      if (action.kind === "say") { add(await api.chat(user, action.message, context)); return; }
      const card = await runAction(user, { ...action, channel: "chat" });
      add([{ id: null, role: "assistant", text: card.text || "", card }]);
    } catch (err) {
      add([{ id: null, role: "assistant", text: err.message }]);
    } finally { setBusy(false); }
  };

  return (
    <aside className="chat">
      <div className="chat-head">Deal Assistant <span className="muted" style={{ color: "#dde" }}>· Teams</span></div>
      <div className="chat-log" ref={log}>
        {messages.length === 0 && <p className="muted">Try: "Will this pass?", "Fix the phasing", "Why was v1 rejected?", "Submit it".</p>}
        {messages.map((m, i) => (
          <div key={m.id ?? `local-${i}`} className={`msg ${m.role}`}>
            {m.text && <div className="text">{m.text}</div>}
            {m.role === "assistant" && <Card card={m.card} onAction={act} busy={busy} />}
          </div>
        ))}
      </div>
      <form onSubmit={send}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder={context ? `About ${context}…` : "Ask about a deal…"} />
        <button className="primary" disabled={busy}>Send</button>
      </form>
    </aside>
  );
}
