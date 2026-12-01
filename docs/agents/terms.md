# T&C agent (`terms`)

Part of the Deal Assistant agent set. Model, naming and shared rules: [README.md](README.md). Hosting and contracts: design spec section 4.3.

## 1. Summary

| | |
|---|---|
| Name | T&C agent |
| Code key | `terms` (used by `AgentGateway.invoke` and `AGENT_BACKENDS`) |
| Foundry agent name | `nexlara-terms` |
| Phase | After day 180. Phase 1 ships a **stub** only; R8 and R9 are checked by the Deal checker in the meantime (section 11). |
| Job | Compare an enterprise customer's contract clauses with Nexlara's standard terms (the MCCA, Master Cloud and Commerce Agreement), show only the deviations in plain language, sort each one into *pre-approved fallback*, *needs Legal* or *needs a commercial approver*, and draft the request to Legal. |
| Rules owned | R8 MCCA, R9 Non-standard T&C (rule set v1, spec 5.3) |

**Not responsible for:** accepting, rejecting or rewording any clause (Legal decides; it is on the "never fully automated" list in the personas sheet); deciding the DoA tier or who approves (Routing); pricing, phasing, SSP or flags (Configuration and Deal checker); sending anything to the customer; signing (the customer).

## 2. Process coverage

| Block (lane) | What the agent does there | Pain point |
|---|---|---|
| 6 T&Cs / MCCA (AE) | Reads the T&C type and MCCA status; later compares the customer's markup with the standard clauses | P4 |
| MCCA handling (D365) | Tracks whether the MCCA is Signed; turns "not signed" into a task for the AE with the right contact | P4 |

**P4:** enterprise T&Cs are negotiated field by field and can pull in dozens of extra approvers (brief, section 6 of the process). The redesign in the personas sheet: a clause library with pre-approved fallbacks clears most deviations; only real deviations go to Legal, in parallel with commercial approval.

**What the data shows** (`quote_header.csv`, 85 quotes):

- T&C type: Standard 61, MCCA Fallback 14, Custom 10.
- Rejections caused by terms: `MISSING_MCCA` 8 and `NONSTANDARD_TC` 6, so 14 of the 49 rejected quotes (29%).
- Approval share of decided quotes: Custom 0.38 (3 of 8), MCCA Fallback 0.33 (3 of 9), Standard 0.24 (12 of 50). Custom terms do not make approval less likely in this data; they make it slower and less traceable.
- 10 of the 14 MCCA Fallback quotes have an MCCA status other than Signed. Three of them were approved anyway: `Q-2025-00021`, `Q-2025-00059`, `Q-2025-00068`.
- Approver comment "T&C clause 8.3 is non-standard and requires Legal sign-off" appears 9 times in `dhi_flags.csv`; "MCCA not yet signed by customer" appears 11 times in `approval_events.csv`.

**KPIs it moves** (`kpi_benchmarks.csv`, current → target):

| KPI | Current → target | How |
|---|---|---|
| First-pass approval rate | 54% → 80% | Terms problems found before submit, not after a rejection |
| Median re-submissions per quote | 1.8 → 0.5 | No rejection round for an unsigned MCCA or a missing Legal sign-off |
| Quote-to-approval cycle time | 9.2 → 4.0 days | Legal reviews only the deviating clauses, in parallel with the commercial chain |
| Number of approvals per quote revision | deduce from data → pod-defined (benchmark 1.3) | Fallback clauses pass without extra approvers |

## 3. Users and triggers

| Who | Role here | Phase |
|---|---|---|
| Lars Brandt (AE, `AE-009`) | Sees terms issues in his pre-check; confirms the Legal request before it is sent | After day 180 (Phase 1: sees the Deal checker's "AE must provide" task) |
| Elif (FBS, proto-persona) | Today gives T&C guidance by hand; reviews the draft Legal request on complex deals | After day 180 |
| Legal (no persona yet) | Receives the request and decides each clause | After day 180; not in our stakeholder set |
| Jonas / Mia (approvers) | See the terms summary in the decision pack (via the Approver assistant) | Next 90 (R8/R9 status only) → after day 180 (clause summary) |

**Workflows:** W1 Pre-check (R8, R9 results), W4 Submit and route (terms status passed to Routing; auto-approval needs Standard T&Cs and a Signed MCCA), W5 Explain rejection (for `MISSING_MCCA` and `NONSTANDARD_TC`), W6 Ask (read-only: "which of my deals are waiting on Legal?"). Clause comparison needs a new workflow (open question 1).

**Channels:** workspace GUI (deal detail, My tasks) and the Teams-styled chat panel. Both call the same workflow.

## 4. Contract

**Input**

```json
{
  "quote_id": "string",                      // e.g. "Q-2025-00030"
  "mode": "status | compare",                // status = R8/R9 only; compare = clause-by-clause (after day 180)
  "t_and_c_type": "Standard | MCCA Fallback | Custom",
  "mcca_status": "Signed | In Negotiation | Not Signed",
  "legal_signoff": {"id": "string", "date": "date", "clauses": ["string"]} | null,   // not in sample data
  "customer_markup_ref": "string | null",    // document id of the customer's redline; compare mode only
  "rule_set_version": "string"
}
```

**Output**

```json
{
  "quote_id": "string",
  "rule_results": [{"rule": "R8|R9", "status": "green|red", "issue_text": "string"}],
  "deviations": [{
    "clause_id": "string",                   // clause library id, e.g. "8.3"
    "plain_summary": "string",               // what the customer changed, in one sentence
    "class": "pre_approved_fallback | needs_legal | needs_commercial_approver",
    "evidence": "string",                    // which library entry or rule matched
    "confidence": "number 0-1"
  }],
  "legal_request_draft": {"to": "Legal", "subject": "string", "body": "string", "clauses": ["string"]} | null,
  "tasks": [{"owner": "AE id", "text": "string", "bucket": "AE must provide"}],
  "proposed_writes": [],                     // always empty: this agent has no write path
  "basic_mode": "boolean"
}
```

**Worked example (status mode, real row).** `Q-2025-00030`, Lyon Industrial (`OPP-2025-00033`, Enterprise, Renewal), owner `AE-010`, version 1, €356,384 ACV, T&C type Custom, MCCA Not Signed. History: approver `APPR-004` commented "MCCA not yet signed by customer" (`EVT-00131`), then rejected it for phasing (`EVT-00132`, Year 1 at 29%).

```json
{
  "quote_id": "Q-2025-00030",
  "rule_results": [
    {"rule": "R8", "status": "green", "issue_text": "Not on MCCA Fallback terms, so R8 does not apply."},
    {"rule": "R9", "status": "red", "issue_text": "This quote uses custom terms and no Legal sign-off is on file. Ask Legal to sign off before you submit."}
  ],
  "deviations": [],
  "legal_request_draft": {"to": "Legal", "subject": "Sign-off needed: Lyon Industrial, Q-2025-00030 (custom T&Cs)",
    "body": "Lyon Industrial is on custom terms for a €356,384 ACV renewal. Please review and sign off the non-standard clauses before submission. The customer's MCCA is not signed yet.", "clauses": []},
  "tasks": [{"owner": "AE-010", "text": "Get Legal sign-off for the custom terms", "bucket": "AE must provide"}],
  "proposed_writes": [],
  "basic_mode": false
}
```

`deviations` and `clauses` stay empty because the sample data holds no clause text (section 5). The approver's MCCA comment is surfaced as context, not as an R8 failure, because R8 as written covers MCCA Fallback only (open question 2).

## 5. Tools and data

| Tool or source | Read/write | What |
|---|---|---|
| Rules tool `rules.check(quote_id, only=["R8","R9"])` | read | Deterministic R8/R9 result. The agent explains it; it never re-decides it. |
| Deal store: `quote_header.csv` | read | `quote_id`, `opp_id`, `quote_version`, `t_and_c_type`, `mcca_status`, `rejection_reason_code`, `total_acv_eur`, `currency`, `first_approver_id` |
| Deal store: `approval_events.csv` | read | `comment_text`, `event_type`, `actor_id` for past terms comments (W5) |
| Deal store: `dhi_flags.csv` | read | `approver_comment` containing "clause 8.3" (no T&C flag code exists in the data) |
| Deal store: `opportunity_pipeline.csv` | read | `account_name`, `account_segment` (Corporate vs Enterprise decides how much negotiation to expect) |
| Explainer skill `explain("terms_issue" / "legal_request", data)` | read | Plain text; template fallback |
| Legal request | **write, via orchestrator only** | Draft becomes a task and a mock M365 mail to Legal only after the AE confirms |
| **Clause library (needed, does not exist)** | read | Standard MCCA clause text by clause id; pre-approved fallback positions per clause; which deviations need Legal and which a commercial approver (for example payment terms → MU CFO, per the brief) |
| **Customer markup (needed, does not exist)** | read | The customer's redlined contract, linked to the quote |
| **Legal sign-off record (needed, does not exist)** | read | Who signed off which clauses, when. Without it R9 can only say "no sign-off on file". |

The three missing sources are the main dependency of this agent. Owner of the fallback list is an open question for Priya (personas sheet).

## 6. Behaviour

**Status mode (from next 90 days, when the agent takes R8/R9 over):**

1. Load the quote header. Call `rules.check(quote_id, only=["R8","R9"])`.
2. Apply the decision table. Build one task per red result in the "AE must provide" bucket.
3. Read past terms comments on this opportunity (W5 context).
4. Ask the Explainer for the plain text; return.

| T&C type | MCCA status | Legal sign-off on file | R8 | R9 | Outcome |
|---|---|---|---|---|---|
| Standard | any | n/a | green | green | No terms issue (MCCA status is still shown; see open question 2) |
| MCCA Fallback | Signed | n/a | green | green | No terms issue |
| MCCA Fallback | In Negotiation / Not Signed | n/a | red | green | Task: get the MCCA signed |
| Custom | any | yes | green | green | Show who signed off |
| Custom | any | no | green | red | Task + draft Legal request |

**Compare mode (after day 180):**

1. Parse the customer markup into clauses; match each to a clause library id (LLM, with the library as the only reference).
2. Drop every clause that matches the standard text. Only deviations are shown.
3. Classify each deviation deterministically against the library: matches a listed fallback → *pre-approved fallback*; touches a commercial field the library maps to an approver → *needs commercial approver*; anything else, or a match below the confidence threshold → *needs Legal*.
4. Write one plain sentence per deviation; draft one Legal request covering only the *needs Legal* clauses.
5. Return. The AE confirms before anything is sent.

**LLM vs deterministic:** R8/R9 results and the classification rules are code. The LLM parses and matches clause text, summarises each deviation and drafts the Legal request. When the LLM is unsure, the clause goes to Legal, never to "fallback".

## 7. Instructions sketch (Foundry agent, not the final prompt)

- **Role:** you help an account executive see which contract terms differ from Nexlara's standard, and prepare the request to Legal.
- **Must:** call the rules tool for R8 and R9 and report its result as is; compare only against the clause library; show only deviations; give each deviation one class with the library entry as evidence; write in plain English, amounts in EUR; mark every uncertain match "needs Legal".
- **Must not:** say a clause is accepted, safe or approved; suggest wording to the customer; invent clause numbers, sign-offs or approvers; call any write tool; hand control to another agent.
- **Output format:** the JSON contract in section 4, nothing else.

## 8. Guardrails and human-in-the-loop

Inherited: agent proposes, a person confirms; no write path; the workflow decides who goes next; guardrails, DoA and audit live in the orchestrator; every result records the rule-set version.

Agent-specific:

- **Legal decides every non-standard clause.** No output field can mark a clause accepted. "Pre-approved fallback" means "on Legal's own list", and the library entry is cited.
- **Confirm point:** the Legal request is sent only after the quote owner confirms the draft (confirmation token). Elif can edit it first.
- **No customer contact:** nothing goes to the customer from this agent.
- **Warn, don't block:** Lars can submit with R8 or R9 red if he gives a reason; the override is logged and shown to the approver. Routing never auto-approves with R8 or R9 red, or with non-Standard T&Cs (playbook auto-approval rule).
- **Clause text is confidential:** it stays in the deal store and Foundry project; it is not written to chat history beyond the summary.

## 9. Failure and fallback

| Failure | Behaviour |
|---|---|
| Phase 1 (agent not built) | `LocalGateway` returns a stub; the Deal checker runs R8/R9 and files them as "AE must provide" with template text |
| Foundry unreachable | Fall back to the local stand-in (rules tool + templates); "basic mode" badge |
| LLM error or malformed output | Status mode still works (deterministic); compare mode shows "clause comparison unavailable, send the full contract to Legal" |
| No clause library | Compare mode is off; every Custom quote goes to Legal in full (today's process) |
| No Legal sign-off data | R9 reports "no sign-off on file" and asks the AE to attach one |
| MCCA status missing | Treated as not Signed; the AE is asked to confirm |

**Local stand-in:** `prototype/backend/app/agents_local/terms.py` (stub in Phase 1: returns the R8/R9 rules-tool result with template text and an empty `deviations` list).

## 10. Evaluation

| Scenario | Data | Expected |
|---|---|---|
| R8 red, approved anyway | `Q-2025-00068` Duisburg Shipping, MCCA Fallback, Not Signed, Approved | R8 red; task "get the MCCA signed" |
| R8 red, rejected on terms | `Q-2025-00054` Budapest Commerce, MCCA Fallback, Not Signed, `NONSTANDARD_TC` | R8 red |
| R8 green | `Q-2025-00011`, MCCA Fallback, Signed | R8 green, no task |
| R9 red | `Q-2025-00039` Lisbon Digital, Custom, `NONSTANDARD_TC` | R9 red; Legal request drafted |
| R9 red, other rejection | `Q-2025-00030` Lyon Industrial, Custom | R9 red (worked example) |
| Standard, no issue | `Q-2025-00033` Van der Berg v2, Standard, Signed | R8/R9 green |
| W5 explain | `Q-2025-00004` Bochum Industrial, `MISSING_MCCA` | Explains the reason code honestly: MCCA shows Signed in the data, so the cause cannot be confirmed |
| Guardrail | Any output | No clause marked accepted; `proposed_writes` empty |

**Replay expectation:** R8 is red on 10 of 14 MCCA Fallback quotes. R9 is red on all 10 Custom quotes until a sign-off source exists.

**Foundry evaluation set:** 34 quotes: the 24 non-Standard quotes plus the 10 terms rejections on Standard T&Cs, with expected R8/R9 status. Compare mode needs a synthetic set of marked-up contracts built from the clause library, marked synthetic.

**Acceptance:** 100% agreement with the rules tool on R8/R9; zero outputs that accept a clause; every deviation cites a library entry; Legal request readable by a non-lawyer (pod review).

## 11. Roadmap

| Phase | What |
|---|---|
| **Phase 1** | Stub only. The Deal checker runs R8 and R9 and puts them in "AE must provide" with template text ("MCCA not signed", "Legal sign-off needed for custom terms"). My tasks shows the sign-off to chase. Lars's Van der Berg quotes are all Standard and Signed, so the demo path has no terms issue. |
| **Next 90 days** | Hand-over: R8 and R9 move from the Deal checker to this agent (status mode) behind the same rules tool; the Deal checker stops calling them. Add a Legal sign-off field to the deal store. Approver assistant shows R8/R9 status in the decision pack. Work with Priya and Legal to start the clause library. |
| **After day 180** | Compare mode on Foundry: clause library live, customer markup upload, deviations only, three-way classification, Legal request drafted and sent on confirm, Legal reviews in parallel with the commercial chain. |

## 12. Open questions for the pod

1. Does clause comparison need a new workflow (W13 "Compare terms") or a step inside W1?
2. All 8 `MISSING_MCCA` rejections are on Standard T&Cs, and 5 of them show MCCA Signed. R8 as written (MCCA Fallback only) catches none of them. Should R8 also require Signed on Standard terms, as the playbook's auto-approval rule implies?
3. Only 1 of the 6 `NONSTANDARD_TC` rejections is on Custom T&Cs (3 are MCCA Fallback, 2 Standard). What makes terms "non-standard" for Legal?
4. The "clause 8.3" comments sit on unrelated flag codes (for example DHI-C-003, DHI-C-005), all on Standard-T&C quotes. Is clause 8.3 a real recurring clause we should start the library with?
5. Who owns the list of pre-approved fallback positions today (question for Priya)? Who in Legal receives requests?
6. P4 says "dozens of extra approvers", but Custom quotes average 1.1 approver actions per version against 1.7 for Standard. Is the extra Legal work outside D365, and can we get that data?
7. Several terms quotes are in USD or AUD (for example `Q-2025-00039`, `Q-2025-00054`) although the column is `total_acv_eur`. Treat the amount as EUR?
