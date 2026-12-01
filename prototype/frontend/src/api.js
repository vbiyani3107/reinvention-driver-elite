async function call(path, options = {}) {
  const res = await fetch(path, options);
  const data = await res.json().catch(() => ({}));
  const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : data.detail;
  if (!res.ok) throw new Error(detail || `Request failed (${res.status})`);
  return data;
}

const post = (path, body) =>
  call(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

const q = (params) => new URLSearchParams(params).toString();

export const api = {
  health: () => call("/api/health"),
  users: () => call("/api/users"),
  deals: (user) => call(`/api/views/deals?${q({ user })}`),
  tasks: (user) => call(`/api/views/tasks?${q({ user })}`),
  processes: (user) => call(`/api/views/processes?${q({ user })}`),
  quote: (user, quoteId) => call(`/api/quotes/${quoteId}?${q({ user })}`),
  audit: (user) => call(`/api/audit?${q({ user })}`),
  precheck: (user, quote_id, channel) => post("/api/workflows/precheck", { user, quote_id, channel }),
  proposeFix: (user, quote_id, fix_ids, channel) => post("/api/workflows/propose_fix", { user, quote_id, fix_ids, channel }),
  confirm: (user, run_id, token, texts, reason, channel) =>
    post("/api/workflows/confirm", { user, run_id, token, texts, reason, channel }),
  submit: (user, quote_id, override_reason, channel) => post("/api/workflows/submit", { user, quote_id, override_reason, channel }),
  explainRejection: (user, quote_id, channel) => post("/api/workflows/explain_rejection", { user, quote_id, channel }),
  reroute: (user, quote_id, to_person_id, channel) => post("/api/workflows/reroute", { user, quote_id, to_person_id, channel }),
  offer: (user, file) => {
    const form = new FormData();
    form.append("user", user);
    form.append("file", file);
    return call("/api/workflows/offer", { method: "POST", body: form });
  },
  chat: (user, text, quote_id) => post("/api/chat", { user, text, quote_id }),
  messages: (user, after) => call(`/api/chat/messages?${q({ user, after })}`),
  ooo: (person_id, on) => post("/api/demo/ooo", { person_id, on }),
  resetDemo: () => post("/api/admin/reset-demo", {}),
};
