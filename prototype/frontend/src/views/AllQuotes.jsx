import { useEffect, useState } from "react";
import { api } from "../api";
import StatusPill from "../components/StatusPill";

const owner = (r) => (r.owner_name && r.owner_name !== r.owner_id ? `${r.owner_name} (${r.owner_id})` : r.owner_id);
const searchable = (r) =>
  [r.quote_id, r.opp_id, r.account, r.owner_id, r.owner_name, r.quote_status, r.license_model, `v${r.version}`].join(" ").toLowerCase();

export default function AllQuotes({ user, refresh, openDeal }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  const [filter, setFilter] = useState("");
  useEffect(() => { api.allQuotes(user).then(setRows).catch((e) => setError(e.message)); }, [user, refresh]);
  if (error) return <p className="error">{error}</p>;
  if (!rows) return <p className="muted">Loading…</p>;
  const words = filter.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = rows.filter((r) => words.every((w) => searchable(r).includes(w)));
  return (
    <section>
      <h2>All quotes</h2>
      <p className="muted">Every quote, whoever owns it. Open one to see it and run the pre-check; nothing can be changed from this sign-in.</p>
      <div className="filter-row">
        <input type="search" aria-label="Filter quotes" placeholder="Filter by quote, account, owner, status…" value={filter}
          onChange={(e) => setFilter(e.target.value)} />
        <span className="muted">{shown.length} of {rows.length} quotes</span>
      </div>
      <table>
        <thead><tr><th>Quote</th><th>Account</th><th>Owner</th><th>Version</th><th>Status</th><th>Licence</th><th>ACV</th></tr></thead>
        <tbody>
          {shown.map((r) => (
            <tr key={r.quote_id} className="clickable" onClick={() => openDeal(r.quote_id)}>
              <td>{r.quote_id}</td><td>{r.account}</td><td>{owner(r)}</td><td>v{r.version}</td>
              <td><StatusPill status={r.quote_status} /></td><td>{r.license_model}</td>
              <td>€{Math.round(r.acv_eur || 0).toLocaleString("en-GB")}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {shown.length === 0 && <p className="muted">No quote matches “{filter}”.</p>}
    </section>
  );
}
