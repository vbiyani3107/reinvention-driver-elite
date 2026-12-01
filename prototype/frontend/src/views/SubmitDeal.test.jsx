import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import SubmitDeal from "./SubmitDeal";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const LINE = "- Munich Tech wants 50 more HCM Onboarding users.";
const NOTES = `My notes: Munich Tech GmbH call (customer declined Copilot recording)\nDate: 24 November 2026\n\n${LINE}`;
const field = (value, n, text) => ({ value, line: n, text, status: "filled", reason: null });

const CARD = {
  type: "capture_confirm", run_id: "RUN-3", token: "tok-3", gateway: "fallback",
  meeting: { meeting_id: "MTG-0003", source: "seller_notes", title: "My notes: Munich Tech GmbH call", meeting_date: "2026-11-24",
    seller: { user_id: "AE-009", name: "Lars Brandt" }, attendees: [] },
  lines: NOTES.split("\n"),
  account: {
    mention: field("Munich Tech GmbH", 1, NOTES.split("\n")[0]), match: "matched",
    candidates: [{ opp_id: "OPP-SYN-0001", account_name: "Munich Tech GmbH", stage: "Proposal", deal_motion: "Upsell",
      geography: "DACH", owner_id: "AE-009", owner_name: "Lars Brandt", yours: true }],
    my_opportunities: [], new_opportunity: { allowed: false, account_name: null, choices: {} },
  },
  contract_start: { ...field("2027-01-01", 5, "- 1 year, start 1 January."), said: "start 1 January" },
  term_years: field(1, 5, "- 1 year, start 1 January."),
  products: [{
    key: "P1", mention: field("HCM Onboarding users", 4, LINE),
    sku: { ...field("NX-HCM-OB-USR", 4, LINE), candidates: [{ sku_id: "NX-HCM-OB-USR", product_name: "Nexlara HCM Onboarding",
      unit_metric: "Users", lifecycle: "Active", successor_sku_id: null, list_price_eur: 30, lep_eur: 16.5 }] },
    quantity: field(50, 4, LINE), price: field({ discount_pct: 15 }, 6, "- 15% discount on Onboarding, same as last time."),
    lifecycle: { status: "Active", successor_sku_id: null, choice_required: false },
  }],
  flags: [], text: "Here's what I found in your meeting summary. Check each field; nothing is saved until you confirm.",
};

const reply = (body, status = 200) => ({ ok: status < 400, status, json: async () => body });

function renderMeetingTab(responses) {
  const fetch = vi.fn();
  responses.forEach((r) => fetch.mockResolvedValueOnce(r));
  vi.stubGlobal("fetch", fetch);
  const onCard = vi.fn();
  const openDeal = vi.fn();
  render(<SubmitDeal user="AE-009" onCard={onCard} openDeal={openDeal} />);
  fireEvent.click(screen.getByRole("tab", { name: "Meeting summary" }));
  return { fetch, onCard, openDeal };
}

describe("SubmitDeal", () => {
  it("switches between Excel offer and Meeting summary tabs", () => {
    render(<SubmitDeal user="AE-009" onCard={vi.fn()} openDeal={vi.fn()} />);
    expect(screen.getByRole("tab", { name: "Excel offer" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByLabelText("Excel offer file")).toBeTruthy();
    expect(screen.queryByLabelText("Meeting summary text")).toBeNull();

    fireEvent.click(screen.getByRole("tab", { name: "Meeting summary" }));
    expect(screen.getByRole("tab", { name: "Meeting summary" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByLabelText("Meeting summary text")).toBeTruthy();
    expect(screen.getByLabelText("Summary file").getAttribute("accept")).toBe(".txt,.md,.docx");
    expect(screen.getByText(/prototype\/sample-data\/meetings\//)).toBeTruthy();
    expect(screen.queryByLabelText("Excel offer file")).toBeNull();

    fireEvent.click(screen.getByRole("tab", { name: "Excel offer" }));
    expect(screen.getByLabelText("Excel offer file")).toBeTruthy();
  });

  it("sends pasted text with the chosen source", async () => {
    const { fetch } = renderMeetingTab([reply(CARD)]);
    const read = screen.getByRole("button", { name: "Read summary" });
    expect(read.disabled).toBe(true);
    fireEvent.click(screen.getByRole("radio", { name: "My own notes" }));
    fireEvent.change(screen.getByLabelText("Meeting summary text"), { target: { value: NOTES } });
    fireEvent.click(read);

    await screen.findByRole("button", { name: "Confirm and create draft" });
    expect(fetch).toHaveBeenCalledTimes(1);
    const [url, options] = fetch.mock.calls[0];
    expect(url).toBe("/api/workflows/capture");
    expect(options.method).toBe("POST");
    expect(options.body).toBeInstanceOf(FormData);
    expect(options.body.get("user")).toBe("AE-009");
    expect(options.body.get("source")).toBe("seller_notes");
    expect(options.body.get("text")).toBe(NOTES);
    expect(options.body.get("file")).toBeNull();
  });

  it("sends an uploaded file instead of text, and no source when the seller didn't pick one", async () => {
    const { fetch } = renderMeetingTab([reply(CARD)]);
    const file = new File(["Meeting recap: x"], "hero-nashville-healthcare-recap.docx");
    fireEvent.change(screen.getByLabelText("Summary file"), { target: { files: [file] } });
    expect(screen.getByLabelText("Meeting summary text").disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Read summary" }));

    await screen.findByRole("button", { name: "Confirm and create draft" });
    const body = fetch.mock.calls[0][1].body;
    expect(body.get("file").name).toBe("hero-nashville-healthcare-recap.docx");
    expect(body.get("text")).toBeNull();
    expect(body.get("source")).toBeNull();
  });

  it("opens the new draft after the seller confirms", async () => {
    const issues = { type: "issues", quote_id: "Q-2026-W0003", version: 1, status: "Fix needed", issues: [], route: {},
      text: "Built draft quote Q-2026-W0003 for Munich Tech GmbH from your meeting summary of 24 Nov 2026." };
    const { fetch, onCard, openDeal } = renderMeetingTab([reply(CARD), reply(issues)]);
    fireEvent.change(screen.getByLabelText("Meeting summary text"), { target: { value: NOTES } });
    fireEvent.click(screen.getByRole("button", { name: "Read summary" }));
    fireEvent.click(await screen.findByRole("button", { name: "Confirm and create draft" }));

    await vi.waitFor(() => expect(openDeal).toHaveBeenCalledWith("Q-2026-W0003"));
    expect(onCard).toHaveBeenCalledWith(issues);
    const [url, options] = fetch.mock.calls[1];
    expect(url).toBe("/api/workflows/capture/confirm");
    expect(JSON.parse(options.body)).toEqual({
      user: "AE-009", run_id: "RUN-3", token: "tok-3", channel: "gui",
      source: "seller_notes", opp_id: "OPP-SYN-0001", new_opportunity: null, contract_start: "2027-01-01", term_years: 1,
      lines: [{ key: "P1", sku_id: "NX-HCM-OB-USR", quantity: 50, discount_pct: 15, unit_price_eur: null, lifecycle_choice: null }],
    });
  });

  it("keeps the card editable after a failed save so the seller can retry", async () => {
    const message = "D365 didn't accept the save, so nothing was saved. Your details are kept; press Confirm to try again.";
    const { openDeal } = renderMeetingTab([reply(CARD), reply({ detail: message }, 503)]);
    fireEvent.change(screen.getByLabelText("Meeting summary text"), { target: { value: NOTES } });
    fireEvent.click(screen.getByRole("button", { name: "Read summary" }));
    fireEvent.change(await screen.findByLabelText("Quantity"), { target: { value: "60" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm and create draft" }));

    expect(await screen.findByText(message)).toBeTruthy();
    expect(screen.getByLabelText("Quantity").value).toBe("60");
    expect(screen.getByRole("button", { name: "Confirm and create draft" }).disabled).toBe(false);
    expect(openDeal).not.toHaveBeenCalled();
  });

  it("drops the card on discard", async () => {
    renderMeetingTab([reply(CARD), reply({ type: "text", text: "Dropped. Nothing was saved." })]);
    fireEvent.change(screen.getByLabelText("Meeting summary text"), { target: { value: NOTES } });
    fireEvent.click(screen.getByRole("button", { name: "Read summary" }));
    fireEvent.click(await screen.findByRole("button", { name: "Discard" }));
    expect(await screen.findByText("Dropped. Nothing was saved.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Confirm and create draft" })).toBeNull();
  });
});
