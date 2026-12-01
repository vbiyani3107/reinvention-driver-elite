# Prototype

The working demo goes here. It must run on `../data/appendix-sample-data/`, not hardcoded data.

Design, screens per role, guardrails and the demo path are in [`../docs/prototype-blueprint.md`](../docs/prototype-blueprint.md).

## Meeting summaries and the QE sign-in

A seller can turn a meeting summary into a draft quote. The summary can be a Microsoft 365 Copilot recap or the seller's own notes. The app reads it and shows a confirm card: the account, products, quantities, prices, term and start date, each with the summary line it came from. Anything missing or unclear is left blank and listed, never guessed. Nothing is saved until the seller presses **Confirm**. Then the app builds the draft quote and pre-checks it, the same as an Excel offer.

### The sample summaries

They are in [`sample-data/meetings/`](sample-data/meetings/). All are synthetic and the people are fictional. That folder's [README](sample-data/meetings/README.md) lists every file, the QE scenario it covers and the result to expect. Each file can be uploaded (`.txt`, `.md` or `.docx`) or pasted.

### Demo step 5c: the hero summary

Sign in as **Lars Brandt** (`AE-009`).

1. Go to **Submit a deal → Meeting summary**. Upload `sample-data/meetings/hero-nashville-healthcare-recap.docx`, or paste the text of the `.md` with the same name. Press **Read summary**.
2. The confirm card shows the meeting (24 November 2026, Lars, the attendees) and Nashville Healthcare (`OPP-2025-00055`, Lars's own). It also shows 200 HCM Employee Central users, 10% discount, 3 years, starting 1 March 2027. Hover a "line 9" tag to see the summary line a value came from.
3. Press **Confirm**. The draft quote is built and pre-checked. Mock CPQ attached an AI capacity unit that has no SSP and no rationale, so the pre-check shows one red and one amber item on that line.
4. Fix it by removing the AI unit, with the reason "Customer declined AI capacity". The quote is now ready.
5. Press **Submit**. It is auto-approved: it is under €250k, and Employee Central at 10% is inside its pre-approved band.
6. Open the **Audit log**. It shows the summary arriving, the proposal, and the draft, with who confirmed it, when, and which summary line each field came from.

Pasting the same summary into the chat gives the same confirm card. Typing "yes" in the chat does not confirm it; the seller uses **Confirm** on the card.

### Other cases to show

Still signed in as Lars:

| Summary | What happens |
|---|---|
| `calgary-energy-upsell-recap.md` | Calgary Energy matches one opportunity (`OPP-2025-00104`), shown with its owner (`AE-042`). It isn't Lars's, so he can't pick it, and the app refuses to save a draft on it. The refusal is in the audit log. |
| `albany-ambiguous-recap.md` | "Albany" could be Albany Healthcare (`OPP-2025-00039`, not Lars's) or Albany Government (`OPP-2025-00049`, his). Nothing is pre-selected; Lars picks Albany Government. |
| `albany-government-customer-hosted-notes.txt` | Notes Lars typed during a call the customer hosted (no Copilot). They are read like a summary and build a draft on Albany Government. |
| `chicago-vague-details-recap.md` | "Around 150–200 users" and no start date: both are left blank and listed under "Missing or unclear". **Confirm** stays off until Lars fills them in. |
| Failed save (use the hero summary) | In **Demo controls**, switch on **Next D365 save fails**, then read the hero summary and press **Confirm**. The app says "D365 didn't accept the save, so nothing was saved. Your details are kept; press Confirm to try again." Nothing half-saved is left behind. Press **Confirm** again and it saves. The switch works once, and **Reset demo data** also turns it off. |

### The QE tester sign-in

On the sign-in page, choose **QE Tester** (`QE-01`, "QE tester (read-only)"). The header shows a "QE tester · read-only" badge.

- The tester sees **All quotes** (every seller's quotes, with a text filter) and the **Audit log** (every entry).
- They can open any quote, pre-check it, and ask why a quote was rejected, in the screens or in the chat ("Check Q-2025-00002").
- They can't change anything. No Fix, Submit, Confirm, Route or Discard buttons are shown, the server refuses every change from `QE-01`, and each refusal is written to the audit log.

QE runs scenarios 1–13 as Lars, with the sample summaries, and scenarios 14–31 as `QE-01`.

### Before the deployed app uses it

The Foundry Capture agent needs a redeploy to learn the new "read a meeting summary" task (`extract_offer`): run `backend/scripts/deploy_agents.py`, then `azd deploy`. A person does this after the changes are approved (plan Task 13). Until then the app still works, using its built-in reader (basic mode), and the audit log shows `gateway: fallback`.

### Checks

- Backend tests, including the whole demo path with step 5c in basic mode: `cd prototype/backend && .venv/bin/pytest -q`.
- After a deploy, the smoke check runs automatically, or on its own: `prototype/backend/.venv/bin/python prototype/backend/scripts/smoke_test.py <APP_URL>`. It reads the hero summary as Lars and expects Nashville Healthcare (`OPP-2025-00055`) from the Foundry Capture agent. A blank field is printed as a warning, not a failure. It only asks for a proposal and then discards it: it never confirms, so nothing is saved, and it resets the demo data at the end.
