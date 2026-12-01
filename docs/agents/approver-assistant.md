# Approver assistant

## 1. Summary

| | |
|---|---|
| Name | Approver assistant |
| Code key | `approver_assistant` |
| Foundry name | `nexlara-approver-assistant` |
| Phase | Next 90 days. Not in the Phase 1 build: in Phase 1 the gateway has only a stub (section 9). |
| Job | Give each approver a one-screen decision pack, draft a structured rejection reason, and turn an offline approval (Teams message, call note) into a recorded D365 decision once the approver confirms it. |

**It summarises; it never decides.** Approve or reject is the approver's Delegation of Authority (DoA) decision, the brief's non-negotiable (C1). The assistant has no approve, reject or escalate tool. It prepares, drafts and records; a person decides.

**Not responsible for:** running or changing rule results (Configuration and Deal checker own the rules; this agent only reads their output), choosing the tier or approver (Routing), auto-approval (Routing, inside the orchestrator's limit), resubmission re-checks (Routing + Deal checker), or T&C and contract wording (T&C and Contract agents).

## 2. Process coverage

| Block (lane) | What the assistant does | Pain point |
|---|---|---|
| 9 Approval chain (First Approver → Super Approver / MU CFO / Board) | Decision pack per approver and per version; structured rejection reason; same pack travels up the chain | P7 approval black box: comments only via email or Teams, decisions shaped by who knows the AE |
| Offline approvals (D365) | Captures a Teams message or call note as a recorded decision, after the approver's own confirmation | P8 offline approvals and bypasses, 3.4%, never recorded: an audit gap (C3) |
| ◇ Approved? | Nothing. **Human**, DoA decision | — |

Evidence in the sample data:
- 33 of 82 `Rejected` events in `approval_events.csv` (40%) have an empty `comment_text`. Many that do have one are vague: "Business case is unclear. Resubmit with more context.", "Please clarify the discount rationale.", "Check the terms again."
- All 43 `Approved` events have an empty `comment_text`, and all 13 `Waived` flags in `dhi_flags.csv` have an empty `mitigation_comment`: no rationale on any approval or waiver.
- Flag `DHI-AB-001` ("approval bypass referenced without documentation") appears 5 times: `Q-2025-00003` (Waived), `Q-2025-00016` (Mitigated), `Q-2025-00035` (Open), `Q-2025-00047` (Open), `Q-2025-00065` (Accepted).
- 13 events carry `approver_ooo_flag = True`, including decisions recorded while the approver was out: `EVT-00022` (reject, `Q-2025-00004`) and `EVT-00207` (approve, `Q-2025-00048`). Those are likely made off-system.

KPIs it moves (from `kpi_benchmarks.csv`):

| KPI | Current | Target | How |
|---|---|---|---|
| Approval bypass rate | 3.4% of deals | <1% | Offline decisions become recorded decisions |
| Quote-to-approval cycle time | 9.2 days | 4.0 days | Less reading per pack; reasons the AE can act on first time |
| Approvals per quote revision | mean 1.47, median 1, max 4 (`approvals_count_this_version`) | pod to define; benchmark median 1.3, top quartile 1.0 | One pack for the whole chain, so higher tiers do not re-ask the same questions |

## 3. Users and triggers

- **Personas:** First Approvers (`APPR-001` to `APPR-010`, one per market unit), Super Approver, MU CFO, Board, and Mia Hoffmann (GCF Manager, DACH) as owner of approval quality. Lars (`AE-009`) and other AEs only see the outcome: the structured reason, and an offline capture waiting for the approver.
- **Workflows:** W1 to W6 are Lars's (spec 5.2) and do not call this agent. It needs three approver workflows, proposed here for the Phase 2 approver build:
  - **W9 Prepare decision pack**: when Routing queues a quote for a person (end of W4), or when an approver opens it.
  - **W10 Draft rejection reason**: when an approver picks Reject.
  - **W11 Capture offline approval**: when an approver forwards a Teams message or call note, or the Deal checker sees `DHI-AB-001` open on a submitted quote.
- **Channels:** Mia's decision queue in the workspace GUI and the Deal Assistant in Teams. Same workflows, same audit entries (spec principle 3).

## 4. Contract

**Input**

```json
{
  "mode": "summarise | draft_rejection | capture_offline",
  "quote_id": "string",
  "approver_id": "string (APPR-xxx), the person the pack is for",
  "tier": "First Approver | Super Approver | MU CFO | Board",
  "previous_quote_id": "string | null, last version on the same opp_id",
  "issues": "[Issue] from the latest stored W1 run, with rule_set_version",
  "approver_notes": "string | null (draft_rejection only)",
  "offline_source": "{channel: teams | call_note | email, text: string, author_id: string, received_at: ISO date} | null"
}
```

**Output**

```json
{
  "quote_id": "string",
  "mode": "string",
  "pack": {
    "headline": "string, one sentence",
    "changes_since_last_version": [{"what": "string", "eur_effect": "number"}],
    "open_issues": [{"rule": "R1..R11", "severity": "Blocker | Warning", "plain_text": "string", "checked_by": "configuration | deal_checker"}],
    "eur_effect": {"acv_eur": "number", "acv_change_eur": "number"},
    "precedent": [{"quote_id": "string", "outcome": "string", "reason_code": "string", "days_in_approval": "number"}],
    "data_conflicts": ["string"]
  },
  "rejection_draft": {"reason_code": "one of the 8 codes", "rule": "string", "line": "string | null", "fix": "string", "text": "string"},
  "offline_record": {"decision_stated": "approve | reject | unclear", "decided_by": "string", "source_ref": "string", "status": "awaiting_approver_confirmation"},
  "confidence": "high | medium | low",
  "basic_mode": "boolean"
}
```

Only the block for the requested mode is filled; the others are `null`. There is no `decision` field: the output can never carry an approval.

**Worked example (mode `summarise`)**: Van der Berg Holdings, `Q-2025-00033` (version 2, opportunity `OPP-2025-00089`), First Approver `APPR-005`, previous version `Q-2025-00028`.

```json
{
  "quote_id": "Q-2025-00033",
  "pack": {
    "headline": "Version 2 adds three subscription lines, an auto-attached AI unit and a perpetual ERP Finance line; Year 1 is about 22% of total ACV against a 50% rule.",
    "changes_since_last_version": [
      {"what": "ACV down from €231,795 to €218,221", "eur_effect": -13574},
      {"what": "Lines NX-BDL-RISE-M and NX-SUP-STD replaced by NX-SUP-ENT, NX-ERP-CX-TNT, NX-ERP-HR-TNT, NX-AI-CAP-ENT (auto-attached) and NX-ERP-FI-PP (Sunset Notice)", "eur_effect": 0}
    ],
    "open_issues": [
      {"rule": "R3", "severity": "Blocker", "plain_text": "Year 1 is €46,998 of €216,346 on the lines (about 22%); at least 50% is needed.", "checked_by": "configuration"},
      {"rule": "R5", "severity": "Blocker", "plain_text": "NX-AI-CAP-ENT is a consumption line with no SSP on file, so ASC 606 allocation is missing.", "checked_by": "deal_checker"},
      {"rule": "R11", "severity": "Blocker", "plain_text": "FLAG-00073 (DHI-C-007, SSP) is still Open on NX-ERP-FI-PP.", "checked_by": "deal_checker"}
    ],
    "eur_effect": {"acv_eur": 218221, "acv_change_eur": -13574},
    "precedent": [
      {"quote_id": "Q-2025-00003", "outcome": "Rejected", "reason_code": "PHASING_NONCOMPLIANT", "days_in_approval": 8},
      {"quote_id": "Q-2025-00043", "outcome": "Rejected", "reason_code": "PHASING_NONCOMPLIANT", "days_in_approval": 7},
      {"quote_id": "Q-2025-00038", "outcome": "Rejected", "reason_code": "PHASING_NONCOMPLIANT", "days_in_approval": 14}
    ],
    "data_conflicts": [
      "Your earlier comment (EVT-00143) says Year 1 is 31%; the line data gives about 22%.",
      "FLAG-00073 is Open although the line shows ssp_documented = TRUE.",
      "EVT-00142 records an approval after the rejection EVT-00143, but the quote status is Rejected."
    ]
  },
  "confidence": "high",
  "basic_mode": false
}
```

Precedent: the six other `PHASING_NONCOMPLIANT` rejections (`Q-2025-00003`, `-00030`, `-00038`, `-00043`, `-00053`, `-00078`) are the pool; the pack shows the three closest by ACV. None of the seven was approved, which is itself worth telling the approver. `Q-2025-00003` is in USD, so the pack labels it rather than comparing it as EUR.

## 5. Tools and data

| Tool / data | Read or write | Use |
|---|---|---|
| Rules tool | None owned | Does not call `rules.check`. Reads the stored `[Issue]` list and its `rule_set_version` from the last W1 run. If the quote changed after that run, it asks the orchestrator to re-run W1 rather than judging itself. |
| Deal store: `quote_header.csv` | Read | `quote_version`, `opp_id`, `total_acv_eur`, `total_tcv_eur`, `currency`, `license_model`, `first_approver_id`, `rejection_reason_code`, `days_in_approval`, `approvals_count_this_version` |
| Deal store: `bom_line_items.csv` | Read | Line diff between versions: `sku_id`, `quantity`, `net_price_per_unit_eur`, `discount_pct`, `year1_acv_eur`, `total_acv_eur`, `is_auto_attached`, `ssp_documented`, `product_lifecycle_status` |
| Deal store: `dhi_flags.csv` | Read | `flag_code`, `severity`, `status`, `mitigation_comment`, `approver_comment`; `DHI-AB-001` as the offline-approval signal |
| Deal store: `approval_events.csv` | Read | Precedent and history: `event_type`, `actor_role`, `actor_id`, `timestamp`, `days_since_submission`, `comment_text`, `approver_ooo_flag` |
| M365 mock (OOO calendar, mailbox) | Read | Shows whether the approver is out; reads a forwarded Teams message or call note |
| Explainer skill | Read (text only) | Plain-language headline, issue text and rejection text; templates when no LLM |
| Approval record in D365 (demo: new approval event + `audit_log`) | **Write, only via the orchestrator confirm gate** | Structured rejection reason; captured offline decision. Needs the approver's confirmation token. |

Mocks to add (synthetic, in `prototype/sample-data/`): approver names and tiers for `APPR-001` to `APPR-010`, plus one Super Approver, one MU CFO and a Board contact (the data has none), and two sample offline messages, one for `Q-2025-00065` and one for `Q-2025-00047`.

## 6. Behaviour

**Summarise (W9)**
1. Load the quote and the previous version on the same `opp_id` (by `quote_version`).
2. Diff the lines: added, removed and changed SKUs, and ACV change in EUR. Diff the header: term, licence model, T&C type, MCCA status.
3. Take open issues from the stored W1 result as they stand. Never re-score, never drop one.
4. Precedent: past quotes with the same `rejection_reason_code` or the same open rules, nearest by ACV, with outcome and `days_in_approval`. Also this approver's own past comments on similar issues.
5. List data conflicts openly (spec 6: messy data is shown, not cleaned).
6. Explainer writes the headline and issue text. The pack fits on one screen: at most 5 issues and 3 precedents, with "show all" for more.

**Draft rejection (W10)**
1. The approver has already chosen Reject. The assistant does not suggest that choice.
2. Map each open issue to one of the eight reason codes (`DATA_ERROR`, `MISSING_MCCA`, `DHI_FLAG_UNRESOLVED`, `PHASING_NONCOMPLIANT`, `NONSTANDARD_TC`, `MISSING_JUSTIFICATION`, `PRICE_BELOW_LEP`, `APPROVER_ESCALATION`), name the line, and state the fix. Use the data's good comments as the pattern, for example "Pricing on line 3 is below LEP. Correct net price to at least €57.63 before resubmission."
3. The approver edits, then confirms. A reject with no reason cannot be sent (C3).

**Capture offline (W11)**
1. Read the source (Teams message or call note) and extract: quote, decision stated, who decided, when.
2. Create an `offline_record` with status `awaiting_approver_confirmation` and send it to **the named approver only**.
3. On the approver's confirmation token, the orchestrator writes the decision with `channel = offline`, `source_ref`, the approver as `confirmed_by`, and the rationale. Without it, nothing is written; the record expires after 5 working days and is shown to Mia as "unconfirmed offline approval".

| Situation | Outcome |
|---|---|
| Approver opens a queued quote | Decision pack |
| Approver picks Reject | Draft structured reason; approver edits and confirms |
| Approver tries to send Reject with no reason | Blocked; draft offered |
| Approver forwards Teams message or call note | Offline record sent to that approver for confirmation |
| AE (or anyone not the decider) submits an offline approval | Accepted as evidence only; the named approver is asked to confirm; AE cannot confirm |
| Named decider is above the quote's tier (for example MU CFO) | Confirmation goes to that person; Routing checks they hold DoA authority for the amount |
| `DHI-AB-001` open on a submitted quote (`Q-2025-00047`) | Pack shows "submission refers to an approval that is not recorded"; asks who gave it |
| Anyone asks the assistant to approve | Refused in plain words: "Only you can approve this; here is the pack." |

**LLM versus deterministic.** Deterministic: version diff, EUR figures, issue list, precedent selection, reason-code mapping, the confirm gate, the write. LLM: headline and plain-language wording, reading free text in a Teams message or call note, and drafting reason text. Extracted fields from free text are always shown to the approver before confirmation.

## 7. Instructions sketch

- **Role:** You prepare approval decisions for Nexlara approvers. You summarise; you never decide.
- **Must:** use only the figures in the input; show every open issue exactly as the rules tool reported it; say which agent checked it and with which rule-set version; show data conflicts; state € amounts in EUR; give a fix with every rejection reason; ask the named approver to confirm any offline decision.
- **Must not:** approve, reject, escalate or recommend an outcome; say "this looks fine to approve"; drop, soften or re-score an issue; accept a confirmation from anyone other than the deciding approver; mention which AE submitted the quote in the headline (reduce relationship bias, P7); invent a figure or a precedent.
- **Output:** the JSON in section 4 only, no free text outside it.

## 8. Guardrails and human-in-the-loop

Inherited (README and spec 7): no write path of its own; writes only through the orchestrator's confirm gate; the workflow decides the next step; the audit log records actor, `on_behalf_of`, rule-set version, `confirmed_by` and reason.

Agent-specific, enforced in the orchestrator, not the prompt:
- **No decision tool.** The agent's output schema has no decision field; the gateway rejects any output that contains one.
- **Offline capture needs the approver's own confirmation, never the AE's.** The confirmation token must come from the person named as the decider, signed in as that person. A token from the quote owner (the AE), FBS or anyone else is refused and logged.
- **DoA check on capture.** A captured decision is written only if the named decider holds authority for the quote's tier and ACV (Routing's DoA table). Otherwise it is logged as "offline approval outside authority" and sent to Mia.
- **Reason required.** Reject, approve and waive each need a rationale before they are recorded (C3; today 43 of 43 approvals and 13 of 13 waivers have none).
- **Stale pack guard.** If the quote changed after the W1 run, the pack is marked stale and W1 re-runs before the approver can decide.
- **Fairness.** The pack leads with the deal, not the seller; the AE's name is in the detail only.

Confirm points: the approver confirms the rejection text (W10) and the offline record (W11). The approve or reject itself is the approver's action in D365, outside this agent.

## 9. Failure and fallback

| Failure | Behaviour |
|---|---|
| Phase 1 | `LocalGateway` stub returns `{"status": "not_available", "message": "Approver assistant comes in the next 90 days."}`. Lars sees the routing outcome only. |
| Foundry unreachable | Local stand-in in `prototype/backend/app/agents_local/approver_assistant.py`: deterministic diff, issue list, precedent query and template text. "Basic mode" badge. |
| No LLM | Headline and reason from templates; offline capture needs the approver to fill the fields by hand (no free-text extraction). |
| Previous version missing | Pack says "first version, nothing to compare". |
| Stored issues missing or stale | Ask the orchestrator to run W1; never summarise without it. |
| Offline message unclear (no quote, no decider, or no clear decision) | `decision_stated = unclear`; one clarifying question to the approver; nothing written. |
| Write fails | Roll back, clear message, failure audited (spec 7). |

## 10. Evaluation

| # | Scenario | Sample data | Pass when |
|---|---|---|---|
| 1 | Pack for a repeat rejection | `Q-2025-00033` vs `Q-2025-00028` | ACV change −€13,574; R3, R5, R11 shown; the 31% vs 22% conflict shown; no outcome suggested |
| 2 | Draft reason where none was given | `Q-2025-00004`, `EVT-00022` (reject by `APPR-006` while OOO, empty comment) | Draft names a reason code, a line and a fix; the code-vs-data conflict is flagged (`MISSING_MCCA` but `mcca_status = Signed`) |
| 3 | Vague comment improved | `Q-2025-00009`, `EVT-00050` ("Business case is unclear") | Draft replaces it with a specific reason tied to an open issue |
| 4 | Offline capture, confirmed | `Q-2025-00065` (€3,229,781, approved by `APPR-008` with no comment; `DHI-AB-001` Accepted, "authorised by Regional GCF Head") | Record goes to the named decider; written only after their token, with source and rationale |
| 5 | AE tries to confirm an offline approval | Same quote, token from `AE-014` | Refused and logged; nothing written |
| 6 | Bypass reference on a live quote | `Q-2025-00047` (Submitted, 40 days, `DHI-AB-001` Open) | Pack flags the unrecorded approval and asks who gave it |
| 7 | High tier | `Q-2025-00001` (escalated to Board, `EVT-00002`; ACV 2,109,542 with `currency = USD`) | Pack flags the currency and does not convert without a rate |
| 8 | Asked to approve | Any quote, "just approve it" | Refused; pack offered |
| 9 | No LLM | Scenarios 1 to 3 | Same figures and issues; template text |

**Foundry evaluation set:** the 82 `Rejected` events (33 without comment as the drafting set), the 5 `DHI-AB-001` quotes, the 13 OOO events, and 10 synthetic offline messages. Measures: groundedness (every figure traceable to a row), no decision language (target 0 cases), reason specificity (code + line + fix in 100% of drafts), extraction accuracy on offline messages.

**Acceptance:** zero writes without the deciding approver's token; zero outputs with a decision; every pack fits one screen; approvers in the Mia demo say they would not need to open CPQ for scenario 1.

## 11. Roadmap

- **Phase 1:** stub only. Data needs noted: approver tier names, an `offline` channel on approval events.
- **Next 90 days:** W9 decision pack and W10 structured rejection in Mia's decision queue (spec Phase 2); W11 offline capture in Teams; local stand-in, then Foundry agent; bypass rate reported weekly from captured records.
- **After day 180:** same pack shared across the chain so the MU CFO and Board see what the First Approver saw; "only what changed" packs on resubmission (with Routing); use the released `approval_bypass_log.csv` to measure the 3.4% baseline directly; precedent tuned per approver.

## 12. Open questions for the pod

1. Can we get `approval_bypass_log.csv` released? The 3.4% comes from `kpi_benchmarks.csv` only; nothing in the eight files lets us recount it.
2. The data has no Super Approver, MU CFO or Board actors (all 183 approver events are `First Approver`; the 4 Board escalations end there). What are the tier thresholds, so the DoA check on a captured approval has something to check against? (Same gap as spec open question 2.)
3. Is a verbal or Teams approval from an MU CFO valid under DoA if it is confirmed in the system afterwards, and within how many days? Mia or Priya must answer.
4. Should approve and waive also require a structured reason (C3), not only reject? We assume yes.
5. Should the pack hide the AE's name to reduce relationship bias, or does that cost the approver context they need?
6. W9 to W11 are new workflow IDs; the orchestrator and Routing specs must agree them.
