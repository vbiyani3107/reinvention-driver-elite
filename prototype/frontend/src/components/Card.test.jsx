import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import Card from "./Card";

afterEach(cleanup);

const issues = {
  type: "issues", quote_id: "Q-2025-00033", version: 2, status: "Fix needed", route: { outcome: "human" },
  issues: [
    { key: "R3:quote", rule_id: "R3", severity: "red", text: "Year 1 is 22%.",
      fix: { fix_id: "R3:quote", bucket: "suggested", changes: [{ op: "set_year1" }] } },
    { key: "R11:FLAG-00073", rule_id: "R11", severity: "red", text: "Open blocker.",
      fix: { fix_id: "R11:FLAG-00073", bucket: "ae_must_provide", changes: [{ op: "set_flag_mitigation" }] } },
  ],
};

function captureCard() {
  const line = "- Agreed scope: 200 HCM Employee Central users, 3 years, start 1 March.";
  const field = (value, n, text) => ({ value, line: n, text, status: "filled", reason: null });
  const card = {
    type: "capture_confirm", run_id: "RUN-1", token: "tok", gateway: "foundry",
    meeting: { meeting_id: "MTG-0001", source: "copilot", title: "Meeting recap: Nashville Healthcare HCM expansion",
      meeting_date: "2026-11-24", seller: { user_id: "AE-009", name: "Lars Brandt" }, attendees: ["Karen Ellis"] },
    lines: ["Meeting recap: Nashville Healthcare HCM expansion", line],
    account: { mention: field("Nashville Healthcare", 1, "Meeting recap: Nashville Healthcare HCM expansion"), match: "matched",
      candidates: [{ opp_id: "OPP-2025-00055", account_name: "Nashville Healthcare", stage: "Negotiation", deal_motion: "Upsell",
        geography: "DACH", owner_id: "AE-009", owner_name: "Lars Brandt", yours: true }],
      my_opportunities: [], new_opportunity: { allowed: false, account_name: null, choices: {} } },
    contract_start: { ...field("2027-03-01", 2, line), said: "start 1 March" }, term_years: field(3, 2, line),
    products: [{ key: "P1", mention: field("HCM Employee Central users", 2, line),
      sku: { ...field("NX-HCM-EC-USR", 2, line), candidates: [{ sku_id: "NX-HCM-EC-USR", product_name: "Nexlara HCM Employee Central",
        unit_metric: "Users", lifecycle: "Active", successor_sku_id: null, list_price_eur: 85, lep_eur: 46.75 }] },
      quantity: field(200, 2, line), price: { value: null, line: null, text: null, status: "blank", reason: null },
      lifecycle: { status: "Active", successor_sku_id: null, choice_required: false } }],
    flags: [], text: "Here's what I found in your meeting summary.",
  };
  return card;
}

describe("Card", () => {
  it("proposes a single fix from the issue list", () => {
    const onAction = vi.fn();
    render(<Card card={issues} onAction={onAction} />);
    fireEvent.click(screen.getAllByText("Fix")[0]);
    expect(onAction).toHaveBeenCalledWith({ kind: "propose", quote_id: "Q-2025-00033", fix_ids: ["R3:quote"] });
    expect(screen.getByText("Fix all I can")).toBeTruthy();
  });

  it("keeps Confirm disabled until a required reason is given", () => {
    const onAction = vi.fn();
    const card = { type: "confirm", run_id: "r1", token: "t1", text: "Confirm?", manual: [],
      items: [{ fix_id: "R5:BOM-00142", summary: "Remove AI unit", eur_effect: -33408, needs_text: false, needs_reason: true }] };
    render(<Card card={card} onAction={onAction} />);
    const confirm = screen.getByText("Confirm");
    expect(confirm.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Text for R5:BOM-00142"), { target: { value: "Customer declined" } });
    fireEvent.click(confirm);
    expect(onAction).toHaveBeenCalledWith({ kind: "confirm", run_id: "r1", token: "t1", texts: { "R5:BOM-00142": "Customer declined" } });
  });

  it("renders the capture confirm card", () => {
    const card = captureCard();
    const onAction = vi.fn();
    render(<Card card={card} onAction={onAction} />);
    expect(screen.getByText("Meeting recap: Nashville Healthcare HCM expansion", { selector: "strong" })).toBeTruthy();
    expect(screen.getByText("Nexlara HCM Employee Central", { selector: "strong" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Confirm and create draft" }));
    expect(onAction.mock.calls[0][0]).toMatchObject({ kind: "confirm_capture", run_id: "RUN-1", token: "tok" });
  });

  it("hides every write button when read-only", () => {
    const cards = [
      issues,
      { type: "confirm", run_id: "r1", token: "t1", text: "Confirm?", manual: [],
        items: [{ fix_id: "R5:BOM-00142", summary: "Remove AI unit", eur_effect: -33408, needs_text: false, needs_reason: true }] },
      { type: "override_needed", quote_id: "Q-2025-00033", text: "Red issues are still open.", issues: ["Year 1 is 22%."] },
      { type: "reroute", quote_id: "Q-2025-00033", to: { person_id: "APPR-006", name: "Anna Schmidt" } },
      { type: "choose_fix", quote_id: "Q-2025-00033", options: [{ fix_id: "R3:quote", summary: "Phase year 1 down to 17.8%" }] },
      captureCard(),
    ];
    const onAction = vi.fn();
    for (const card of cards) {
      render(<Card card={card} onAction={onAction} readOnly />);
      // Every button on these cards writes (fix, confirm, submit, route, capture), so none may show.
      expect(screen.queryAllByRole("button").map((b) => b.textContent), card.type).toEqual([]);
      cleanup();
    }
    expect(onAction).not.toHaveBeenCalled();

    render(<Card card={issues} onAction={onAction} readOnly />);
    expect(screen.getByText("Year 1 is 22%.")).toBeTruthy();
    expect(screen.getByText(/read-only/i)).toBeTruthy();
    cleanup();
    render(<Card card={cards[3]} onAction={onAction} readOnly />);
    expect(screen.getByText(/Anna Schmidt/)).toBeTruthy();
  });

  it("keeps every write button for a seller", () => {
    render(<Card card={issues} onAction={vi.fn()} />);
    expect(screen.getAllByRole("button", { name: "Fix" })).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Submit" })).toBeTruthy();
  });
});
