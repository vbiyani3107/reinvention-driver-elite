import { useState } from "react";
import { api } from "../api";

export default function DemoControls({ onCard, onReset }) {
  const [note, setNote] = useState("");
  const toggle = async (on) => {
    const { nudged } = await api.ooo("APPR-005", on);
    setNote(on ? `Jonas Weber is out of office. Nudged about: ${nudged.join(", ") || "no waiting quotes"}.` : "Jonas Weber is back.");
    onCard(null);
  };
  const reset = async () => {
    await api.resetDemo();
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
        {note && <p>{note}</p>}
      </div>
    </section>
  );
}
