import { useState } from "react";
import { api } from "../api";

export default function SubmitDeal({ user, openDeal, onCard }) {
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const upload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true); setError(null);
    try { const card = await api.offer(user, file); onCard(card); openDeal(card.quote_id); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); e.target.value = ""; }
  };
  return (
    <section>
      <h2>Submit a deal</h2>
      <div className="card">
        <p>Upload your Excel offer. I'll build the draft quote in CPQ (nothing is submitted), then pre-check it.</p>
        <input type="file" accept=".xlsx" onChange={upload} disabled={busy} />
        <p className="muted">Samples: prototype/sample-data/offer-chicago-manufacturing.xlsx, offer-munich-tech-upsell.xlsx</p>
        {error && <p className="error">{error}</p>}
      </div>
      <p className="muted">To submit an existing quote, open it from My deals.</p>
    </section>
  );
}
