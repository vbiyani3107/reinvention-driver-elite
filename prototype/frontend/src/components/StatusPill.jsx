const TONE = {
  Ready: "good",
  Approved: "good",
  "Fix needed": "bad",
  Rejected: "bad",
  "Needs approval": "warn",
  Submitted: "warn",
  Draft: "muted",
};

export default function StatusPill({ status }) {
  return <span className={`pill pill-${TONE[status] || "muted"}`}>{status}</span>;
}
