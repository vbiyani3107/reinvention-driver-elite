import { useState } from "react";
import { api } from "../api";

export default function DemoControls({ onCard, onReset }) {
  const [note, setNote] = useState("");
  const [failArmed, setFailArmed] = useState(false);
  const toggle = async (on) => {
    const { nudged } = await api.ooo("APPR-005", on);
    setNote(on ? `Jonas Weber is out of office. Nudged about: ${nudged.join(", ") || "no waiting quotes"}.` : "Jonas Weber is back.");
    onCard(null);
  };
  const toggleFail = async (on) => {
    try {
      const { armed } = await api.failNextSave(on);
      setFailArmed(armed);
      setNote(armed ? "The next save to D365 will fail, and nothing will be saved." : "Saves to D365 work normally again.");
    } catch (e) { setNote(e.message); }
  };
  const reset = async () => {
    await api.resetDemo();
    setFailArmed(false);
    setNote("Demo data reset: every quote is back to the sample data.");
    onReset?.();
    onCard(null);
  };
  return (
    <section>
      <h2>Demo controls</h2>
      <p className="muted">Simulate events that would come from Microsoft 365 in the real system.</p>
      <div className="card">
        <button onClick={() => toggle(true)}>Jonas Weber (First Approver, DACH) goes out of office</button>
        <button onClick={() => toggle(false)}>Jonas is back</button>
        <button onClick={reset}>Reset demo data</button>
        <div>
          <label className="switch">
            <input type="checkbox" checked={failArmed} onChange={(e) => toggleFail(e.target.checked)} />
            Next D365 save fails
          </label>
          <p className="muted">
            One time only: the next draft saved from a meeting summary or an Excel offer is refused by D365, and nothing is
            saved. The seller keeps the details and can press Confirm again. It turns itself off after that save, and Reset demo
            data turns it off too.
          </p>
        </div>
        {note && <p>{note}</p>}
      </div>
    </section>
  );
}
