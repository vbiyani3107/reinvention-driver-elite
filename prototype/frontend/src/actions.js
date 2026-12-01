import { api } from "./api";

// One place where a button becomes a workflow call, for the GUI and the chat alike.
export function runAction(user, a) {
  const ch = a.channel || "gui";
  switch (a.kind) {
    case "precheck":
      return api.precheck(user, a.quote_id, ch);
    case "propose":
      return api.proposeFix(user, a.quote_id, a.fix_ids, ch);
    case "confirm":
      return api.confirm(user, a.run_id, a.token, a.texts || {}, a.reason || null, ch);
    case "submit":
      return api.submit(user, a.quote_id, a.override_reason || null, ch);
    case "reroute":
      return api.reroute(user, a.quote_id, a.to_person_id, ch);
    case "explain":
      return api.explainRejection(user, a.quote_id, ch);
    case "confirm_capture":
      return api.confirmCapture(user, a.run_id, a.token, a.choices, ch);
    case "discard_capture":
      return api.discardCapture(user, a.run_id, a.token, ch);
    default:
      return Promise.reject(new Error(`Unknown action ${a.kind}`));
  }
}
