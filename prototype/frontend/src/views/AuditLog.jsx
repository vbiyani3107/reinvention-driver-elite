import { useEffect, useState } from "react";
import { api } from "../api";

export default function AuditLog({ user, refresh, readOnly = false }) {
  const [rows, setRows] = useState([]);
  useEffect(() => { (readOnly ? api.auditAll() : api.audit(user)).then(setRows); }, [user, refresh, readOnly]);
  return (
    <section>
      <h2>Audit log</h2>
      <p className="muted">Every step, from the chat and from clicks: who, when, why, which rule version, and whether a Foundry agent wrote the wording.</p>
      {readOnly && <p className="muted">QE tester: showing every entry, for every user.</p>}
      <table>
        <thead><tr><th>Time</th><th>Actor</th><th>Channel</th><th>Workflow · step</th><th>Quote</th><th>Confirmed by</th><th>Reason</th><th>Rules</th><th>Answered by</th></tr></thead>
        <tbody>
          {[...rows].reverse().map((e) => (
            <tr key={e.id} title={JSON.stringify(e.output)}>
              <td>{e.timestamp?.slice(11)}</td><td>{e.actor}</td><td>{e.channel}</td><td>{e.workflow} · {e.step}</td>
              <td>{e.quote_id}</td><td>{e.confirmed_by}</td><td>{e.reason}</td><td>{e.rule_set_version}</td>
              <td>{e.gateway && <span className={`pill ${e.gateway === "foundry" ? "pill-good" : "pill-muted"}`}>{e.gateway === "foundry" ? "Foundry agent" : e.gateway}</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
