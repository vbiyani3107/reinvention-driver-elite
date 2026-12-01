import { useEffect, useState } from "react";
import { api } from "../api";
import StatusPill from "../components/StatusPill";

export default function MyProcesses({ user, refresh, openDeal }) {
  const [rows, setRows] = useState(null);
  useEffect(() => { api.processes(user).then(setRows); }, [user, refresh]);
  if (!rows) return <p className="muted">Loading…</p>;
  return (
    <section>
      <h2>My processes</h2>
      <p className="muted">Where each submitted quote is, with whom, and for how long.</p>
      {rows.map((r) => (
        <details key={r.quote_id} className="card">
          <summary>
            <strong>{r.account}</strong> {r.quote_id} v{r.version} <StatusPill status={r.quote_status} />{" "}
            {r.with_whom && <>with {r.with_whom} · </>}{r.days ?? "?"} days (usually about {r.expected_days})
            <button onClick={() => openDeal(r.quote_id)}>Open</button>
          </summary>
          <ul>
            {r.events.map((e, i) => (
              <li key={i}>{e.timestamp?.slice(0, 10)} · {e.event_type} by {e.actor_role} {e.actor_id}{e.comment_text && `: "${e.comment_text}"`}</li>
            ))}
          </ul>
        </details>
      ))}
    </section>
  );
}
