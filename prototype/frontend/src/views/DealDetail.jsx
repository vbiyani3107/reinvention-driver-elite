import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { runAction } from "../actions";
import Card from "../components/Card";
import { formatDate } from "../components/CaptureCard";

const MEETING_SOURCE = { copilot: "Copilot summary", seller_notes: "seller's notes" };

export default function DealDetail({ user, quoteId, refresh, onCard, readOnly = false }) {
  const [quote, setQuote] = useState(null);
  const [card, setCard] = useState(null);
  const [extra, setExtra] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  // An action on a historical quote answers for its new working copy, and the page then switches to that id.
  const carried = useRef(null);

  useEffect(() => { api.quote(user, quoteId).then(setQuote).catch((e) => setError(e.message)); }, [user, quoteId, refresh]);
  useEffect(() => {
    const kept = carried.current?.quote_id === quoteId ? carried.current : null;
    carried.current = null;
    if (kept?.type === "issues") { setCard(kept); setExtra(null); return; }
    setExtra(kept);
    api.precheck(user, quoteId, "gui").then(setCard).catch((e) => setError(e.message));
  }, [user, quoteId]);

  const act = async (action) => {
    setBusy(true); setError(null);
    try {
      const next = await runAction(user, { ...action, channel: "gui" });
      if (next.type === "issues") { setCard(next); setExtra(null); } else setExtra(next);
      if (next.quote_id && next.quote_id !== quoteId) carried.current = next;
      onCard(next);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  };

  if (!quote) return <p className="muted">{error || "Loading…"}</p>;
  const h = quote.header;
  return (
    <section>
      <h2>{quote.opp?.account_name} · {h.quote_id} v{h.quote_version}</h2>
      <p className="muted">
        {h.quote_status} · {h.license_model} · ACV €{Math.round(h.total_acv_eur || 0).toLocaleString("en-GB")} · {h.contract_start_date} → {h.contract_end_date}
        {h.source_quote_id && <> · working copy of {h.source_quote_id}</>}
      </p>
      {quote.meeting && (
        <p className="meeting-line">
          From meeting: {[quote.meeting.title || quote.meeting.meeting_id, formatDate(quote.meeting.meeting_date)].filter(Boolean).join(", ")}
          {" "}({MEETING_SOURCE[quote.meeting.source] || quote.meeting.source})
        </p>
      )}
      {h.quote_status === "Rejected" && <button disabled={busy} onClick={() => act({ kind: "explain", quote_id: h.quote_id })}>Why was this rejected?</button>}
      {error && <p className="error">{error}</p>}
      {extra && (extra.type === "text" ? <div className="card">{extra.text}</div> : <Card card={extra} onAction={act} busy={busy} readOnly={readOnly} />)}
      <Card card={card} onAction={act} busy={busy} readOnly={readOnly} />
      <h3>Lines</h3>
      <table>
        <thead><tr><th>SKU</th><th>Product</th><th>Qty</th><th>Net / unit</th><th>Floor</th><th>Disc.</th><th>Licence</th><th>Year 1</th><th>Total</th></tr></thead>
        <tbody>
          {quote.lines.map((l) => (
            <tr key={l.bom_id} className={l.removed ? "removed" : ""} title={l.removed_reason || ""}>
              <td>{l.sku_id}{l.is_auto_attached && " (auto)"}</td><td>{l.product_name}</td><td>{l.quantity}</td>
              <td>€{(l.net_price_per_unit_eur || 0).toFixed(2)}</td><td>€{(l.lep_per_unit_eur || 0).toFixed(2)}</td>
              <td>{l.discount_pct}%</td><td>{l.license_model}</td>
              <td>€{Math.round(l.year1_acv_eur || 0).toLocaleString("en-GB")}</td><td>€{Math.round(l.total_acv_eur || 0).toLocaleString("en-GB")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
