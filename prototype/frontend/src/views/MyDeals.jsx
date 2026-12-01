import { useEffect, useState } from "react";
import { api } from "../api";
import StatusPill from "../components/StatusPill";

export default function MyDeals({ user, refresh, openDeal }) {
  const [rows, setRows] = useState(null);
  useEffect(() => { api.deals(user).then(setRows); }, [user, refresh]);
  if (!rows) return <p className="muted">Loading…</p>;
  return (
    <section>
      <h2>My deals</h2>
      <table>
        <thead><tr><th>Account</th><th>Quote</th><th>Version</th><th>Licence</th><th>ACV</th><th>Issues</th><th>Status</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.quote_id} className="clickable" onClick={() => openDeal(r.quote_id)}>
              <td>{r.account}</td><td>{r.quote_id}</td><td>v{r.version}</td><td>{r.license_model}</td>
              <td>€{Math.round(r.acv_eur || 0).toLocaleString("en-GB")}</td>
              <td>{r.open_issues} ({r.red_issues} red)</td><td><StatusPill status={r.readiness} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
