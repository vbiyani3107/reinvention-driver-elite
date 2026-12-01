import { useState } from "react";
import CaptureCard from "./CaptureCard";
import StatusPill from "./StatusPill";

const euro = (v) => (v == null ? "" : `€${Math.round(v).toLocaleString("en-GB")}`);
const BUCKET = { housekeeping: "Housekeeping", suggested: "Suggested fix", ae_must_provide: "Needs you" };

function IssuesCard({ card, onAction, busy }) {
  const fixable = card.issues.filter((i) => i.fix && i.fix.changes.length);
  return (
    <div className="card">
      <div className="card-head">
        <strong>{card.quote_id}</strong> <span className="muted">v{card.version}</span> <StatusPill status={card.status} />
      </div>
      {card.text && <p>{card.text}</p>}
      {card.applied?.length > 0 && (
        <p className="muted">
          Applied: {card.applied.join(" ")} Re-checked only: {card.rechecked.join(", ")}.
        </p>
      )}
      {card.issues.length === 0 && <p>No issues found. {card.route?.outcome === "human" ? "This one still needs an approver." : ""}</p>}
      <ul className="issues">
        {card.issues.map((i) => (
          <li key={i.key} className={`issue sev-${i.severity}`}>
            <div>{i.text}</div>
            {i.fix && <span className="bucket">{BUCKET[i.fix.bucket]}</span>}
            {i.fix?.changes.length > 0 && (
              <button disabled={busy} onClick={() => onAction({ kind: "propose", quote_id: card.quote_id, fix_ids: [i.fix.fix_id] })}>
                Fix
              </button>
            )}
          </li>
        ))}
      </ul>
      <div className="row">
        {fixable.length > 1 && (
          <button disabled={busy} onClick={() => onAction({ kind: "propose", quote_id: card.quote_id, fix_ids: fixable.map((i) => i.fix.fix_id) })}>
            Fix all I can
          </button>
        )}
        <button className="primary" disabled={busy} onClick={() => onAction({ kind: "submit", quote_id: card.quote_id })}>
          Submit
        </button>
      </div>
    </div>
  );
}

function ConfirmCard({ card, onAction, busy }) {
  const [texts, setTexts] = useState(() =>
    Object.fromEntries(card.items.filter((i) => i.needs_text).map((i) => [i.fix_id, i.draft_text || ""]))
  );
  const [done, setDone] = useState(false);
  const missing = card.items.some((i) => (i.needs_text || i.needs_reason) && !(texts[i.fix_id] || "").trim());
  return (
    <div className="card confirm">
      <p>{card.text}</p>
      <ul>
        {card.items.map((i) => (
          <li key={i.fix_id}>
            {i.summary} {i.eur_effect != null && <span className="muted">({euro(i.eur_effect)})</span>}
            {(i.needs_text || i.needs_reason) && (
              <textarea
                aria-label={`Text for ${i.fix_id}`}
                placeholder={i.needs_reason ? "Reason (the approver will see it)" : "Text"}
                value={texts[i.fix_id] || ""}
                onChange={(e) => setTexts({ ...texts, [i.fix_id]: e.target.value })}
              />
            )}
          </li>
        ))}
      </ul>
      {card.manual?.length > 0 && <p className="muted">Needs a person: {card.manual.join(" ")}</p>}
      <div className="row">
        <button
          className="primary"
          disabled={busy || done || missing}
          onClick={() => {
            setDone(true);
            onAction({ kind: "confirm", run_id: card.run_id, token: card.token, texts });
          }}
        >
          Confirm
        </button>
      </div>
    </div>
  );
}

function OverrideCard({ card, onAction, busy }) {
  const [reason, setReason] = useState("");
  return (
    <div className="card warn">
      <p>{card.text}</p>
      <ul>{card.issues.map((t) => <li key={t}>{t}</li>)}</ul>
      <textarea aria-label="Override reason" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why submit now?" />
      <button disabled={busy || !reason.trim()} onClick={() => onAction({ kind: "submit", quote_id: card.quote_id, override_reason: reason })}>
        Submit anyway
      </button>
    </div>
  );
}

export default function Card({ card, onAction, busy = false, readOnly = false }) {
  if (!card) return null;
  switch (card.type) {
    case "capture_confirm":
      return <CaptureCard card={card} onAction={onAction} busy={busy} readOnly={readOnly} />;
    case "issues":
      return <IssuesCard card={card} onAction={onAction} busy={busy} />;
    case "confirm":
      return <ConfirmCard card={card} onAction={onAction} busy={busy} />;
    case "override_needed":
      return <OverrideCard card={card} onAction={onAction} busy={busy} />;
    case "status":
      return (
        <div className={`card ${card.outcome === "auto_approved" ? "good" : ""}`}>
          <StatusPill status={card.outcome === "auto_approved" ? "Approved" : "Submitted"} /> <p>{card.text}</p>
        </div>
      );
    case "reroute":
      return (
        <div className="card warn">
          <button disabled={busy} onClick={() => onAction({ kind: "reroute", quote_id: card.quote_id, to_person_id: card.to.person_id })}>
            Route to {card.to.name}
          </button>
        </div>
      );
    case "choose_fix":
      return (
        <div className="card">
          {card.options.map((o) => (
            <button key={o.fix_id} disabled={busy} onClick={() => onAction({ kind: "propose", quote_id: card.quote_id, fix_ids: [o.fix_id] })}>
              {o.summary}
            </button>
          ))}
        </div>
      );
    case "choose_deal":
      return (
        <div className="card">
          {card.options.map((o) => (
            <button key={o.quote_id} disabled={busy} onClick={() => onAction({ kind: "say", message: o.message || o.quote_id })}>
              {o.label}
            </button>
          ))}
        </div>
      );
    case "clarify":
    case "next_step":
      // Yes / No and similar buttons: each one sends its message to the chat, like typing it.
      return (
        <div className="card">
          {card.options.map((o) => (
            <button key={o.label} disabled={busy} onClick={() => onAction({ kind: "say", message: o.message })}>
              {o.label}
            </button>
          ))}
        </div>
      );
    default:
      return null; // "text" cards are shown as the message text
  }
}
