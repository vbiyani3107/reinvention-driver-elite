import { useState } from "react";
import { api } from "../api";
import { runAction } from "../actions";
import Card from "../components/Card";
import { SOURCE_LABEL } from "../components/CaptureCard";

const TABS = [["excel", "Excel offer"], ["meeting", "Meeting summary"]];

export default function SubmitDeal({ user, openDeal, onCard }) {
  const [tab, setTab] = useState("excel");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [source, setSource] = useState(null);
  const [text, setText] = useState("");
  const [file, setFile] = useState(null);
  const [fileKey, setFileKey] = useState(0);
  const [card, setCard] = useState(null);
  const [note, setNote] = useState(null);

  const upload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true); setError(null);
    try { const card = await api.offer(user, file); onCard(card); openDeal(card.quote_id); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); e.target.value = ""; }
  };

  const read = async () => {
    setBusy(true); setError(null); setNote(null); setCard(null);
    try { setCard(await api.capture(user, file ? { file, source } : { text, source })); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); }
  };

  // Answers false on an error so the capture card re-enables Confirm with the seller's values intact.
  const act = async (action) => {
    setBusy(true); setError(null);
    try {
      const next = await runAction(user, { ...action, channel: "gui" });
      if (next.type === "issues") { onCard(next); openDeal(next.quote_id); return true; }
      setCard(null);
      setNote(next.text || null);
      onCard(next);
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    } finally { setBusy(false); }
  };

  const pickFile = (e) => { setFile(e.target.files?.[0] || null); setCard(null); setNote(null); };
  const clearFile = () => { setFile(null); setFileKey((k) => k + 1); };
  const switchTab = (key) => { setTab(key); setError(null); };

  return (
    <section>
      <h2>Submit a deal</h2>
      <div className="tabs" role="tablist">
        {TABS.map(([key, label]) => (
          <button key={key} role="tab" aria-selected={tab === key} className={tab === key ? "active" : ""} onClick={() => switchTab(key)}>
            {label}
          </button>
        ))}
      </div>
      {tab === "excel" && (
        <div className="card" role="tabpanel">
          <p>Upload your Excel offer. I'll build the draft quote in CPQ (nothing is submitted), then pre-check it.</p>
          <input type="file" aria-label="Excel offer file" accept=".xlsx" onChange={upload} disabled={busy} />
          <p className="muted">Samples: prototype/sample-data/offer-chicago-manufacturing.xlsx, offer-munich-tech-upsell.xlsx</p>
          {error && <p className="error">{error}</p>}
        </div>
      )}
      {tab === "meeting" && (
        <div role="tabpanel">
          <div className="card meeting-input">
            <p>
              Paste or upload a meeting summary or your own notes. I'll read the account, products, quantities, prices, term and
              start date and show you where each one came from. Nothing is saved until you confirm.
            </p>
            <fieldset className="source-pick">
              <legend>Where is the text from?</legend>
              {Object.entries(SOURCE_LABEL).map(([value, label]) => (
                <label key={value}>
                  <input type="radio" name="meeting-source" value={value} checked={source === value} onChange={() => setSource(value)} />
                  {label}
                </label>
              ))}
            </fieldset>
            <p className="muted">Not sure? Leave it: I'll tell from the first lines, and you can change it on the card.</p>
            <textarea aria-label="Meeting summary text" rows={10} value={text} disabled={!!file} onChange={(e) => setText(e.target.value)}
              placeholder="Paste the Copilot recap or your notes here…" />
            <div className="file-pick">
              <span className="muted">or upload a file:</span>
              <input key={fileKey} type="file" aria-label="Summary file" accept=".txt,.md,.docx" onChange={pickFile} disabled={busy} />
              {file && <button className="link" onClick={clearFile}>Clear file</button>}
            </div>
            {file && <p className="muted">Using {file.name}. Clear the file to paste text instead.</p>}
            <div className="row">
              <button className="primary" disabled={busy || (!file && !text.trim())} onClick={read}>Read summary</button>
            </div>
            <p className="muted">
              Samples: prototype/sample-data/meetings/ (start with hero-nashville-healthcare-recap.docx; the README lists every scenario)
            </p>
          </div>
          {note && <div className="card">{note}</div>}
          {card && card.type === "capture_confirm" && <Card key={card.run_id} card={card} onAction={act} busy={busy} />}
          {error && <p className="error">{error}</p>}
        </div>
      )}
      <p className="muted">To submit an existing quote, open it from My deals.</p>
    </section>
  );
}
