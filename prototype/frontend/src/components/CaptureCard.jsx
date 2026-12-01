import { useId, useState } from "react";

export const SOURCE_LABEL = { copilot: "Copilot summary", seller_notes: "My own notes" };

export const formatDate = (iso) => {
  if (!iso) return "";
  const d = new Date(`${iso}T00:00:00Z`);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
};

const FIELD_LABEL = {
  account: "Account", contract_start: "Start date", term_years: "Term", sku: "Product", mention: "Product",
  quantity: "Quantity", price: "Price", lifecycle: "Product",
};
const PRICE_KINDS = [["discount", "% discount"], ["unit", "€ per unit"], ["list", "List price"]];
const PRICE_INPUT_LABEL = { discount: "Discount %", unit: "€ per unit" };
const NEW_OPP_FIELDS = [["account_segment", "Segment"], ["geography", "Geography"], ["deal_motion", "Deal motion"]];
const FLAGGED_LIFECYCLES = ["Sunset Notice", "Deprecated"];

const str = (v) => (v == null ? "" : String(v));
const filled = (field) => field?.status === "filled";
const proposed = (field) => (filled(field) ? str(field.value) : "");
const isDate = (s) => /^\d{4}-\d{2}-\d{2}$/.test(s) && !Number.isNaN(new Date(`${s}T00:00:00Z`).getTime());

function proposedPrice(field) {
  const v = (filled(field) && field.value) || {};
  if (v.unit_price_eur != null) return { kind: "unit", value: str(v.unit_price_eur) };
  if (v.discount_pct != null) return { kind: "discount", value: str(v.discount_pct) };
  return { kind: "list", value: "" };
}

function rowFrom(p) {
  const price = proposedPrice(p.price);
  return { id: p.key, key: p.key, p, sku_id: proposed(p.sku), quantity: proposed(p.quantity), priceKind: price.kind, price: price.value, choice: null };
}

function knownProducts(card) {
  const known = new Map();
  [...(card.catalogue || []), ...(card.products || []).flatMap((p) => p.sku?.candidates || [])].forEach((c) => {
    if (c?.sku_id && !known.has(c.sku_id)) known.set(c.sku_id, c);
  });
  return known;
}

function lifecycleOf(row, known) {
  if (row.p?.lifecycle?.status && row.sku_id === proposed(row.p.sku)) return row.p.lifecycle;
  const c = known.get(row.sku_id);
  return { status: c?.lifecycle || null, successor_sku_id: c?.successor_sku_id || null };
}

function priceOk(row) {
  if (row.priceKind === "list") return true;
  const v = row.price === "" ? NaN : Number(row.price);
  return row.priceKind === "discount" ? v >= 0 && v <= 100 : v > 0;
}

const rowOk = (row, known) =>
  row.sku_id.trim() !== "" && Number(row.quantity) > 0 && priceOk(row) &&
  (lifecycleOf(row, known).status !== "Deprecated" || row.choice != null);

function SourceTag({ field, edited, lines }) {
  if (edited) return <span className="src-tag you" title="Entered or changed by you">you</span>;
  if (!filled(field) || !field.line) return null;
  return <span className="src-tag" title={field.text ?? lines?.[field.line - 1] ?? ""}>line {field.line}</span>;
}

function Field({ id, label, tag, children, wide = false }) {
  return (
    <div className={`cap-field${wide ? " wide" : ""}`}>
      <span className="cap-label"><label htmlFor={id}>{label}</label>{tag}</span>
      {children}
    </div>
  );
}

const ownerText = (c) => (c.owner_name && c.owner_name !== c.owner_id ? `${c.owner_name} (${c.owner_id})` : c.owner_id);
const productText = (c) =>
  `${c.product_name} (${c.sku_id})${FLAGGED_LIFECYCLES.includes(c.lifecycle) ? ` · ${c.lifecycle}` : ""}`;

export default function CaptureCard({ card, onAction, busy = false, readOnly = false }) {
  const uid = useId();
  const lines = card.lines || [];
  const meeting = card.meeting || {};
  const acct = card.account || {};
  const candidates = acct.candidates || [];
  const myOpps = acct.my_opportunities || [];
  const newOpp = acct.new_opportunity || {};
  const oppChoices = newOpp.choices || {};
  const known = knownProducts(card);
  const proposedName = str(newOpp.account_name?.value ?? acct.mention?.value);

  const [source, setSource] = useState(meeting.source || "copilot");
  const [mode, setMode] = useState(() => {
    if (acct.match === "matched" && candidates.length === 1 && candidates[0].yours) return `opp:${candidates[0].opp_id}`;
    return newOpp.allowed ? "new" : "";
  });
  const [mine, setMine] = useState("");
  const [opp, setOpp] = useState({ account_name: proposedName, account_segment: "", geography: "", deal_motion: "", close_date_target: "" });
  const [start, setStart] = useState(proposed(card.contract_start));
  const [term, setTerm] = useState(proposed(card.term_years));
  const [rows, setRows] = useState(() => (card.products || []).map(rowFrom));
  const [added, setAdded] = useState(0);
  const [sent, setSent] = useState(false);

  const oppId = mode.startsWith("opp:") ? mode.slice(4) : mode === "mine" ? mine || null : null;
  const chosen = candidates.find((c) => c.opp_id === oppId) || myOpps.find((o) => o.opp_id === oppId);
  const termNumber = Number(term);
  const accountOk = mode === "new" ? NEW_OPP_FIELDS.concat([["account_name"]]).every(([k]) => opp[k].trim() !== "") : !!oppId;
  const ready = accountOk && isDate(start) && Number.isInteger(termNumber) && termNumber >= 1 && termNumber <= 10 &&
    rows.length > 0 && rows.every((r) => rowOk(r, known));

  const setRow = (id, change) => setRows((prev) => prev.map((r) => (r.id === id ? { ...r, ...change } : r)));
  const addRow = () => {
    setRows((prev) => [...prev, { id: `added-${added}`, key: null, p: null, sku_id: "", quantity: "", priceKind: "list", price: "", choice: null }]);
    setAdded((n) => n + 1);
  };

  const choices = () => ({
    source,
    opp_id: mode === "new" ? null : oppId,
    new_opportunity: mode === "new"
      ? { account_name: opp.account_name.trim(), account_segment: opp.account_segment, geography: opp.geography,
          deal_motion: opp.deal_motion, close_date_target: opp.close_date_target || null }
      : null,
    contract_start: start,
    term_years: termNumber,
    lines: rows.map((r) => {
      const lc = lifecycleOf(r, known);
      const choice = lc.status === "Deprecated" ? r.choice : null;
      return {
        key: r.key,
        sku_id: choice === "successor" ? lc.successor_sku_id : r.sku_id.trim(),
        quantity: Number(r.quantity),
        discount_pct: r.priceKind === "discount" ? Number(r.price) : null,
        unit_price_eur: r.priceKind === "unit" ? Number(r.price) : null,
        lifecycle_choice: choice,
      };
    }),
  });

  // The parent answers false when the call failed, so the seller can press Confirm again with the same values.
  const send = (action) => {
    setSent(true);
    Promise.resolve(onAction(action)).then((ok) => { if (ok === false) setSent(false); }, () => setSent(false));
  };

  const flagLabel = (flag) => {
    const product = flag.product && card.products?.find((p) => p.key === flag.product);
    const name = product ? str(product.mention?.value) || product.key : flag.product;
    return [name, FIELD_LABEL[flag.field] || flag.field].filter(Boolean).join(" · ");
  };

  const mention = str(acct.mention?.value);
  const mentionTag = <SourceTag field={acct.mention} lines={lines} />;
  const cs = card.contract_start;

  return (
    <div className="card capture">
      {card.text && <p>{card.text}</p>}
      <fieldset disabled={readOnly}>
        <div className="cap-section cap-meeting">
          <strong>{meeting.title || "Meeting"}</strong>
          <div className="muted">
            {formatDate(meeting.meeting_date) || "No meeting date"} · {meeting.seller?.name || meeting.seller?.user_id}
            {" · "}{card.gateway === "foundry" ? "read by the Capture agent" : "read by plain code"}
          </div>
          {meeting.attendees?.length > 0 && <div className="muted">With {meeting.attendees.join("; ")}</div>}
          <Field id={`${uid}-source`} label="Source">
            <select id={`${uid}-source`} value={source} onChange={(e) => setSource(e.target.value)}>
              {Object.entries(SOURCE_LABEL).map(([v, label]) => <option key={v} value={v}>{label}</option>)}
            </select>
          </Field>
          {lines.length > 0 && (
            <details className="cap-lines">
              <summary>Show the summary ({lines.length} lines)</summary>
              <ol>{lines.map((l, i) => <li key={i}>{l || "\u00a0"}</li>)}</ol>
            </details>
          )}
        </div>

        <div className="cap-section">
          <h4>Account</h4>
          {acct.match === "matched" && <p>The summary names {mention} {mentionTag}</p>}
          {acct.match === "ambiguous" && <p>Several opportunities match "{mention}". Pick one. {mentionTag}</p>}
          {acct.match === "not_found" && <p>{mention} isn't in D365. Nothing has been created. {mentionTag}</p>}
          {acct.match === "none" && <p>The summary doesn't name an account. Pick one of your opportunities or create a new one.</p>}
          {candidates.map((c) => (
            <div key={c.opp_id} className={`cap-choice${c.yours ? "" : " locked"}`}>
              <label>
                <input type="radio" name={`${uid}-account`} disabled={!c.yours} checked={mode === `opp:${c.opp_id}`}
                  onChange={() => setMode(`opp:${c.opp_id}`)} />
                <span>
                  <strong>{c.account_name}</strong> · {c.opp_id} · {c.stage} · {c.deal_motion}, {c.geography}{" "}
                  {c.yours ? <span className="pill pill-good">yours</span> : <span className="muted">owner {ownerText(c)}</span>}
                </span>
              </label>
              {!c.yours && (
                <div className="cap-note">{c.account_name} belongs to {ownerText(c)}. You can only build quotes on your own opportunities.</div>
              )}
            </div>
          ))}
          {myOpps.length > 0 && (
            <div className="cap-choice">
              <label>
                <input type="radio" name={`${uid}-account`} checked={mode === "mine"} disabled={!mine} onChange={() => setMode("mine")} />
                Pick one of mine
              </label>
              <select aria-label="One of my opportunities" value={mine}
                onChange={(e) => { setMine(e.target.value); setMode(e.target.value ? "mine" : ""); }}>
                <option value="">Choose…</option>
                {myOpps.map((o) => <option key={o.opp_id} value={o.opp_id}>{o.account_name} · {o.opp_id} · {o.stage}</option>)}
              </select>
            </div>
          )}
          {newOpp.allowed && (
            <div className="cap-choice">
              <label>
                <input type="radio" name={`${uid}-account`} checked={mode === "new"} onChange={() => setMode("new")} />
                Create a draft new opportunity
              </label>
              {mode === "new" && (
                <div className="cap-grid">
                  <Field id={`${uid}-name`} label="Account name" wide
                    tag={<SourceTag field={newOpp.account_name ?? acct.mention} edited={opp.account_name !== proposedName} lines={lines} />}>
                    <input id={`${uid}-name`} value={opp.account_name} onChange={(e) => setOpp({ ...opp, account_name: e.target.value })} />
                  </Field>
                  {NEW_OPP_FIELDS.map(([k, label]) => (
                    <Field key={k} id={`${uid}-${k}`} label={label}>
                      <select id={`${uid}-${k}`} value={opp[k]} onChange={(e) => setOpp({ ...opp, [k]: e.target.value })}>
                        <option value="">Choose…</option>
                        {(oppChoices[k] || []).map((v) => <option key={v} value={v}>{v}</option>)}
                      </select>
                    </Field>
                  ))}
                  <Field id={`${uid}-close`} label="Close date (optional)">
                    <input id={`${uid}-close`} type="date" value={opp.close_date_target}
                      onChange={(e) => setOpp({ ...opp, close_date_target: e.target.value })} />
                  </Field>
                </div>
              )}
            </div>
          )}
          {chosen?.stage?.startsWith("Closed") && (
            <p className="cap-warn">This opportunity is {chosen.stage}. You can still build a draft on it; check it's the right one.</p>
          )}
        </div>

        <div className="cap-section">
          <h4>Terms</h4>
          <div className="cap-grid">
            <Field id={`${uid}-start`} label="Start date"
              tag={<SourceTag field={cs} edited={start !== proposed(cs)} lines={lines} />}>
              <input id={`${uid}-start`} type="date" value={start} onChange={(e) => setStart(e.target.value)} />
            </Field>
            <Field id={`${uid}-term`} label="Term (years)"
              tag={<SourceTag field={card.term_years} edited={term !== proposed(card.term_years)} lines={lines} />}>
              <input id={`${uid}-term`} type="number" min="1" max="10" step="1" value={term} onChange={(e) => setTerm(e.target.value)} />
            </Field>
          </div>
          {filled(cs) && cs.said && start === proposed(cs) && (
            <p className="muted">
              Read "{cs.said}" on line {cs.line}{meeting.meeting_date ? `; the meeting was on ${formatDate(meeting.meeting_date)}` : ""}.
            </p>
          )}
        </div>

        <div className="cap-section">
          <h4>Products</h4>
          {rows.length === 0 && <p className="muted">No products. Add one from the catalogue.</p>}
          {rows.map((r) => {
            const p = r.p;
            const lc = lifecycleOf(r, known);
            const candidatesForRow = p?.sku?.candidates || [];
            const choose = p && (p.sku?.status === "choose" || candidatesForRow.length > 1);
            const fixed = p && !choose && filled(p.sku);
            const info = known.get(r.sku_id);
            const price = proposedPrice(p?.price);
            const priceEdited = !!p && (r.priceKind !== price.kind || r.price !== price.value);
            const id = `${uid}-${r.id}`;
            return (
              <div key={r.id} className="cap-product">
                {p && (
                  <div className="muted">"{str(p.mention?.value)}" <SourceTag field={p.mention} lines={lines} /></div>
                )}
                {fixed && (
                  <div className="cap-sku">
                    <strong>{info?.product_name || r.sku_id}</strong> <span className="muted">{r.sku_id}</span>{" "}
                    <SourceTag field={p.sku} lines={lines} />
                  </div>
                )}
                {choose && (
                  <Field id={`${id}-sku`} label="Product" wide>
                    <select id={`${id}-sku`} value={r.sku_id} onChange={(e) => setRow(r.id, { sku_id: e.target.value, choice: null })}>
                      <option value="">Pick a product</option>
                      {candidatesForRow.map((c) => <option key={c.sku_id} value={c.sku_id}>{productText(c)}</option>)}
                    </select>
                  </Field>
                )}
                {!fixed && !choose && (
                  <Field id={`${id}-sku`} label="Product SKU" wide tag={info && <span className="muted"> {info.product_name}</span>}>
                    <input id={`${id}-sku`} list={`${uid}-catalogue`} placeholder="SKU, for example NX-HCM-EC-USR" value={r.sku_id}
                      onChange={(e) => setRow(r.id, { sku_id: e.target.value.toUpperCase(), choice: null })} />
                  </Field>
                )}
                {p && !filled(p.sku) && p.sku?.reason && <p className="cap-reason">{p.sku.reason}</p>}
                <div className="cap-grid">
                  <Field id={`${id}-qty`} label="Quantity"
                    tag={<SourceTag field={p?.quantity} edited={!!p && r.quantity !== proposed(p.quantity)} lines={lines} />}>
                    <input id={`${id}-qty`} type="number" min="0" step="any" value={r.quantity}
                      onChange={(e) => setRow(r.id, { quantity: e.target.value })} />
                  </Field>
                  <Field id={`${id}-price`} label="Price" tag={<SourceTag field={p?.price} edited={priceEdited} lines={lines} />}>
                    <div className="cap-price">
                      <select id={`${id}-price`} value={r.priceKind} onChange={(e) => setRow(r.id, { priceKind: e.target.value })}>
                        {PRICE_KINDS.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
                      </select>
                      {r.priceKind !== "list" && (
                        <input aria-label={PRICE_INPUT_LABEL[r.priceKind]} type="number" min="0" step="any" value={r.price}
                          onChange={(e) => setRow(r.id, { price: e.target.value })} />
                      )}
                    </div>
                    {r.priceKind === "list" && (
                      <span className="muted">{p && price.kind === "list" && !p.price?.reason ? "List price (no price in the summary)" : "List price"}</span>
                    )}
                  </Field>
                </div>
                {lc.status === "Deprecated" && (
                  <div className="cap-lifecycle">
                    <p>Deprecated product: keep it (the pre-check will flag it) or use the successor.</p>
                    <label>
                      <input type="radio" name={`${id}-lifecycle`} checked={r.choice === "keep"} onChange={() => setRow(r.id, { choice: "keep" })} />
                      Keep {r.sku_id}
                    </label>
                    <label>
                      <input type="radio" name={`${id}-lifecycle`} checked={r.choice === "successor"} disabled={!lc.successor_sku_id}
                        onChange={() => setRow(r.id, { choice: "successor" })} />
                      Use the successor {lc.successor_sku_id && `(${known.get(lc.successor_sku_id)?.product_name || lc.successor_sku_id})`}
                    </label>
                  </div>
                )}
                {lc.status === "Sunset Notice" && (
                  <p className="muted">Sunset Notice{lc.successor_sku_id ? `: the successor is ${lc.successor_sku_id}` : ""}. It stays on the quote unless you change it.</p>
                )}
                {!readOnly && <button className="link" onClick={() => setRows((prev) => prev.filter((x) => x.id !== r.id))}>Remove</button>}
              </div>
            );
          })}
          <datalist id={`${uid}-catalogue`}>
            {[...known.values()].map((c) => <option key={c.sku_id} value={c.sku_id}>{c.product_name}</option>)}
          </datalist>
          {!readOnly && <button onClick={addRow}>Add a product</button>}
        </div>

        {card.flags?.length > 0 && (
          <div className="cap-section cap-flags">
            <h4>Missing or unclear</h4>
            <ul>
              {card.flags.map((flag, i) => <li key={i}><strong>{flagLabel(flag)}:</strong> {flag.reason}</li>)}
            </ul>
          </div>
        )}
      </fieldset>

      {!readOnly && (
        <>
          <div className="row">
            <button className="primary" disabled={busy || sent || !ready}
              onClick={() => send({ kind: "confirm_capture", run_id: card.run_id, token: card.token, choices: choices() })}>
              Confirm and create draft
            </button>
            <button disabled={busy || sent} onClick={() => send({ kind: "discard_capture", run_id: card.run_id, token: card.token })}>
              Discard
            </button>
          </div>
          {!ready && <p className="muted">Confirm is available once the account, start date, term and every product row are filled in.</p>}
        </>
      )}
    </div>
  );
}
