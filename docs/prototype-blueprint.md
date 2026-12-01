# Reinvention Driver Elite: prototype blueprint

A small web app that runs on the Appendix A CSVs. Mocked is fine; it needs to work end to end, not look like production.

## Readiness (as of 1 Dec 2026)

| Deliverable | Status |
|---|---|
| Story, diagnosis, data evidence, ranked problems | Ready (playbook page) |
| Future-state workflow: who does what, where agents act | Ready |
| Pod roles, persona-session plan, pitch order | Ready |
| Value logic: KPIs, the three kinds of value | Ready |
| Working demo, end to end | Not built |
| Architecture diagram | Not drawn: agents, data flows, human decision points, failure handling |
| Business case figures | Ready: investment, run cost and break-even by phase in `docs/business-case.md` (volume derived from the data: 300 deals a year) |
| Pitch deck (5–7 slides) | Not built: the content is on the page |

## 1. Login: who you are decides what you see

In the demo, a sign-in screen with a role picker: Lars (AE), Mia (GCF approver), Priya (Finance), Sasha (CRO), a renewal executive (CRE). In the real system this would be single sign-on through D365. Each role has permissions: an AE can edit only their own deals, an approver can approve only within their authority, and nobody can bypass the approval rules.

## 2. What each person can do after signing in

### Lars, the AE: "My deals"
- Every quote shows one of three health statuses: Ready, Fix needed, Needs approval. He also sees where it is, with whom, and for how long.
- He opens a quote and the pre-check panel lists each issue in plain language, linked to the exact line, with a proposed fix. For example: "Year 1 is 38% of the total; it must be at least 50%. Move €40k into year 1?"
- Apply fix asks him to confirm, the change is written and logged, and only the affected checks re-run.
- He can upload his Excel offer, and the quote prep agent builds a draft quote from it, so nothing is typed twice.
- He submits only when the quote is green, or amber with a justification.
- He can ask the chat things like "Why was this rejected?" or "Change the term to 3 years and re-check."

### Mia, the approver and GCF manager: "Decisions"
- Her queue holds only deals that need judgement, sorted by risk and age. Clean deals below the threshold are auto-approved and appear in an audit feed she can spot-check.
- Each deal comes with a decision pack: what's unusual compared with policy, the seller's reasoning, how each flag stands, the ASC 606 status, and similar past deals.
- Approve or Reject requires a reason code and a comment.
- On a resubmission she sees only what changed.
- Her portfolio view shows deals waiting more than 10 days, open blockers, and approvers who are out of office.

### Priya, Finance: "Compliance"
- Consumption and overage lines missing an SSP, and products with no published SSP.
- The rules and thresholds the agents follow. Every change is versioned and logged with who made it.

### Sasha, the CRO: "Pipeline health"
- Revenue sitting in approval, cycle time, first-pass rate, and where and why deals stall.
- A weekly report on request.

### The renewal executive (CRE): "Renewals at risk"
- High-risk renewals with nobody engaged yet, plus one click to assign themselves.

## 3. Notifications

| Today | Reinvention Driver Elite |
|---|---|
| An email for every event; the discussion happens in reply chains | A notification only when you need to act: fix needed, decision needed, approved. It states the reason and links straight to the deal. |
| AEs chase approvers | Live status on the deal |
| Approvers out of office stall deals | Automatic reassignment to a backup approver |
| Deals sit unnoticed | Time-limit nudges: reminder after X days, then escalation |
| Managers get flooded | A daily or weekly digest |
| Discussion lost in email and Teams | One thread per deal, stored on the deal record |

## 4. How rework disappears

- Problems are caught before submission, so the rejection that caused the rework never happens.
- Fixes are applied in the app, not worked out by hand.
- Every rejection must state a reason.
- Only affected checks and approvers re-run.
- Data is entered once: offer to quote, no re-typing.
- Routine issues (such as removing an auto-attached AI unit) are handled in the app. ServiceNow tickets only for genuine system faults, created automatically with context.

## 5. Observability

**Process observability (Mia, Sasha):** where every deal is, how long it has been there, where it's stuck and why.

**Agent observability (trust and audit):**
- Every agent action logged: input, output, rule version, confidence, who confirmed it.
- Accuracy tracking: did deals the pre-check passed actually get approved?
- People overruling the agent are tracked; repeated overrides mean a rule needs fixing.
- Guardrails block actions such as approving above authority or pricing below LEP; each blocked attempt is logged.
- Safe failure: if CPQ is unavailable or the agent isn't confident, the deal goes to a person with a clear message. A switch turns the agents off and falls back to the manual process.

## 6. Demo path to rehearse

1. Sign in as Lars and open one of his real rejected quotes from the data.
2. The pre-check shows 3 issues explained in plain language. Apply the fixes and the quote turns green.
3. Submit. The routing agent auto-approves it, or sends it to Mia if it's above the threshold.
4. Sign in as Mia: the decision pack shows only what matters. Approve with a reason.
5. Show the audit log: every step, with who, when and why.
6. Sign in as Sasha: the dashboard has updated. Ask the chat for this week's approval report.

## 7. How to build it in a day

- Rules engine for the definite checks, in plain code on the CSVs: price below LEP; year 1 at least 50% of total ACV; SSP present on consumption and overage lines; MCCA status; auto-attached AI unit justified; deprecated SKUs; contract length of 1–3 years.
- An LLM only where it adds value: plain-language explanations, the decision-pack summary, and the chat, which calls tools over the data rather than inventing answers.
- A local copy of the data plus an audit-log table, so changes and deletions are real but safe.
- Must have: demo path steps 1–6. Nice to have: Excel offer upload, renewals view, notification digests.
