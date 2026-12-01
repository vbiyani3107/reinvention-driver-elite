import { useEffect, useState } from "react";
import { api } from "./api";
import ChatPanel from "./chat/ChatPanel";
import Logo from "./components/Logo";
import AllQuotes from "./views/AllQuotes";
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
const READ_ONLY_VIEWS = [["all", "All quotes"], ["audit", "Audit log"]];

export const viewsFor = (user) => (user?.read_only ? READ_ONLY_VIEWS : VIEWS);

const initials = (name = "") => name.split(" ").map((p) => p[0]).join("").slice(0, 2).toUpperCase();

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
  const signIn = (u) => { setUser(u); setView(viewsFor(u)[0][0]); };
  const openDeal = (id) => { setQuoteId(id); setView("deal"); };
  const onCard = (card) => {
    bump();
    if (card?.quote_id && view === "deal" && card.quote_id !== quoteId) setQuoteId(card.quote_id);
  };

  if (!user) {
    return (
      <div className="picker-page">
        <div className="picker card">
          <Logo size={44} light={false} />
          <h2>Quotes that pass the first time.</h2>
          <p className="muted">Sign in as (stands in for single sign-on):</p>
          {users.map((u) => (
            <button key={u.user_id} className="person" disabled={u.phase > 1} onClick={() => signIn(u)}>
              <span className="avatar">{initials(u.name)}</span>
              <span><strong>{u.name}</strong><br /><span className="muted">{u.role}{u.phase > 1 && ` · Phase ${u.phase}`}</span></span>
            </button>
          ))}
        </div>
      </div>
    );
  }

  const readOnly = !!user.read_only;
  const views = viewsFor(user);
  const shows = (key) => view === key && views.some(([k]) => k === key);
  const props = { user: user.user_id, refresh, openDeal, onCard, readOnly };
  return (
    <div className="app">
      <header className="top">
        <Logo />
        {health?.llm_mode === "basic" && <span className="badge">basic mode</span>}
        {health && !health.agents_enabled && <span className="badge">agents off</span>}
        {health && health.agents_enabled && !health.foundry && <span className="badge">Foundry agents off</span>}
        {health?.foundry && health.agents_enabled && health.llm_mode === "llm" && (
          <span className="live"><span className="dot" />Foundry agents live</span>
        )}
        {readOnly && <span className="badge read-only" title="Can open and pre-check any quote, but can't change anything">QE tester · read-only</span>}
        <span className="me"><span className="avatar">{initials(user.name)}</span>{user.name}</span>
      </header>
      <nav className="nav">
        {views.map(([key, label]) => (
          <button key={key} className={view === key ? "active" : ""} onClick={() => setView(key)}>{label}</button>
        ))}
      </nav>
      <main className="main">
        {shows("all") && <AllQuotes {...props} />}
        {shows("tasks") && <MyTasks {...props} />}
        {shows("deals") && <MyDeals {...props} />}
        {shows("processes") && <MyProcesses {...props} />}
        {shows("submit") && <SubmitDeal {...props} />}
        {shows("audit") && <AuditLog {...props} />}
        {shows("demo") && <DemoControls {...props} onReset={() => setChatEpoch((n) => n + 1)} />}
        {view === "deal" && quoteId && <DealDetail {...props} quoteId={quoteId} />}
      </main>
      {/* Reset rebuilds chat_messages and restarts its ids, so the panel must start over too. */}
      <ChatPanel key={chatEpoch} user={user.user_id} readOnly={readOnly} quoteId={view === "deal" ? quoteId : null} onCard={onCard} />
    </div>
  );
}
