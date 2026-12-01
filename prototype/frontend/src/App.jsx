import { useEffect, useState } from "react";
import { api } from "./api";
import ChatPanel from "./chat/ChatPanel";
import AuditLog from "./views/AuditLog";
import DealDetail from "./views/DealDetail";
import DemoControls from "./views/DemoControls";
import MyDeals from "./views/MyDeals";
import MyProcesses from "./views/MyProcesses";
import MyTasks from "./views/MyTasks";
import SubmitDeal from "./views/SubmitDeal";

const VIEWS = [
  ["tasks", "My tasks"], ["deals", "My deals"], ["processes", "My processes"],
  ["submit", "Submit a deal"], ["audit", "Audit log"], ["demo", "Demo controls"],
];

export default function App() {
  const [users, setUsers] = useState([]);
  const [health, setHealth] = useState(null);
  const [user, setUser] = useState(null);
  const [view, setView] = useState("tasks");
  const [quoteId, setQuoteId] = useState(null);
  const [refresh, setRefresh] = useState(0);
  const [chatEpoch, setChatEpoch] = useState(0);

  useEffect(() => {
    api.users().then(setUsers);
    api.health().then(setHealth);
  }, []);

  const bump = () => setRefresh((n) => n + 1);
  const openDeal = (id) => { setQuoteId(id); setView("deal"); };
  const onCard = (card) => {
    bump();
    if (card?.quote_id && view === "deal" && card.quote_id !== quoteId) setQuoteId(card.quote_id);
  };

  if (!user) {
    return (
      <div className="picker card">
        <h2>Deal Assistant</h2>
        <p className="muted">Sign in as (stands in for single sign-on):</p>
        {users.map((u) => (
          <button key={u.user_id} disabled={u.phase > 1} onClick={() => setUser(u)}>
            {u.name}, {u.role} {u.phase > 1 && `(Phase ${u.phase})`}
          </button>
        ))}
      </div>
    );
  }

  const props = { user: user.user_id, refresh, openDeal, onCard };
  return (
    <div className="app">
      <header className="top">
        <strong>Reinvention Driver Elite · Deal Assistant</strong>
        {health?.llm_mode === "basic" && <span className="badge">basic mode</span>}
        {health && !health.agents_enabled && <span className="badge">agents off</span>}
        {health && health.agents_enabled && !health.foundry && <span className="badge">Foundry agents off</span>}
        <span style={{ marginLeft: "auto" }}>{user.name}</span>
      </header>
      <nav className="nav">
        {VIEWS.map(([key, label]) => (
          <button key={key} className={view === key ? "active" : ""} onClick={() => setView(key)}>{label}</button>
        ))}
      </nav>
      <main className="main">
        {view === "tasks" && <MyTasks {...props} />}
        {view === "deals" && <MyDeals {...props} />}
        {view === "processes" && <MyProcesses {...props} />}
        {view === "submit" && <SubmitDeal {...props} />}
        {view === "audit" && <AuditLog {...props} />}
        {view === "demo" && <DemoControls {...props} onReset={() => setChatEpoch((n) => n + 1)} />}
        {view === "deal" && quoteId && <DealDetail {...props} quoteId={quoteId} />}
      </main>
      {/* Reset rebuilds chat_messages and restarts its ids, so the panel must start over too. */}
      <ChatPanel key={chatEpoch} user={user.user_id} quoteId={view === "deal" ? quoteId : null} onCard={onCard} />
    </div>
  );
}
