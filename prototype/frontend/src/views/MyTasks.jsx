import { useEffect, useState } from "react";
import { api } from "../api";

export default function MyTasks({ user, refresh, openDeal }) {
  const [tasks, setTasks] = useState(null);
  useEffect(() => { api.tasks(user).then(setTasks); }, [user, refresh]);
  if (!tasks) return <p className="muted">Loading…</p>;
  return (
    <section>
      <h2>My tasks</h2>
      {tasks.length === 0 && <p>Nothing needs you right now.</p>}
      {tasks.map((t, i) => (
        <div key={i} className="card task">
          <span className="task-source">{t.source}</span>
          <span className="task-title">{t.title}</span>
          {t.quote_id && <button className="primary" onClick={() => openDeal(t.quote_id)}>Open</button>}
        </div>
      ))}
    </section>
  );
}
