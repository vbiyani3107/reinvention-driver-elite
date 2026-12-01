import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import Card from "./Card";

const issues = {
  type: "issues", quote_id: "Q-2025-00033", version: 2, status: "Fix needed", route: { outcome: "human" },
  issues: [
    { key: "R3:quote", rule_id: "R3", severity: "red", text: "Year 1 is 22%.",
      fix: { fix_id: "R3:quote", bucket: "suggested", changes: [{ op: "set_year1" }] } },
    { key: "R11:FLAG-00073", rule_id: "R11", severity: "red", text: "Open blocker.",
      fix: { fix_id: "R11:FLAG-00073", bucket: "ae_must_provide", changes: [{ op: "set_flag_mitigation" }] } },
  ],
};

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
});
