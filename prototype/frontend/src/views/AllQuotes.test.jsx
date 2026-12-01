import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import AllQuotes from "./AllQuotes";
import { viewsFor } from "../App";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const ROWS = [
  { quote_id: "Q-2025-00002", opp_id: "OPP-2025-00002", account: "Berlin Logistics AG", owner_id: "AE-021", owner_name: "AE-021",
    version: 1, quote_status: "Draft", license_model: "Subscription", acv_eur: 412345.6 },
  { quote_id: "Q-2025-00027", opp_id: "OPP-2025-00104", account: "Calgary Energy", owner_id: "AE-042", owner_name: "AE-042",
    version: 3, quote_status: "Rejected", license_model: "Subscription", acv_eur: 2173372 },
  { quote_id: "Q-2025-00033", opp_id: "OPP-2025-00055", account: "Nashville Healthcare", owner_id: "AE-009", owner_name: "Lars Brandt",
    version: 2, quote_status: "Draft", license_model: "Subscription+Overage", acv_eur: 27300 },
];

function renderAll() {
  const fetch = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ROWS });
  vi.stubGlobal("fetch", fetch);
  const openDeal = vi.fn();
  render(<AllQuotes user="QE-01" openDeal={openDeal} refresh={0} />);
  return { fetch, openDeal };
}

const bodyRows = () => screen.getAllByRole("row").slice(1);

describe("AllQuotes", () => {
  it("lists every quote with its owner and filters by text", async () => {
    const { fetch } = renderAll();
    expect(await screen.findByText("Calgary Energy")).toBeTruthy();
    expect(fetch.mock.calls[0][0]).toBe("/api/views/all-quotes?user=QE-01");
    expect(bodyRows()).toHaveLength(3);
    expect(screen.getByText("Lars Brandt (AE-009)")).toBeTruthy();
    expect(screen.getByText("AE-042")).toBeTruthy();
    expect(screen.getByText("€2,173,372")).toBeTruthy();
    expect(screen.getByText("3 of 3 quotes")).toBeTruthy();

    const filter = screen.getByLabelText("Filter quotes");
    fireEvent.change(filter, { target: { value: "lars" } });
    expect(bodyRows().map((r) => r.cells[0].textContent)).toEqual(["Q-2025-00033"]);
    fireEvent.change(filter, { target: { value: "rejected" } });
    expect(bodyRows().map((r) => r.cells[0].textContent)).toEqual(["Q-2025-00027"]);
    fireEvent.change(filter, { target: { value: "nothing like this" } });
    expect(screen.getByText("No quote matches “nothing like this”.")).toBeTruthy();
  });

  it("opens a quote on click", async () => {
    const { openDeal } = renderAll();
    fireEvent.click(await screen.findByText("Calgary Energy"));
    expect(openDeal).toHaveBeenCalledWith("Q-2025-00027");
  });

  it("shows the error when the list is refused", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 403, json: async () => ({ detail: "Only the QE tester sign-in can list every quote." }) }));
    render(<AllQuotes user="AE-009" openDeal={vi.fn()} refresh={0} />);
    expect(await screen.findByText("Only the QE tester sign-in can list every quote.")).toBeTruthy();
  });
});

describe("viewsFor", () => {
  it("read-only users only see All quotes and Audit log", () => {
    expect(viewsFor({ user_id: "QE-01", read_only: true })).toEqual([["all", "All quotes"], ["audit", "Audit log"]]);
    const seller = viewsFor({ user_id: "AE-009" }).map(([key]) => key);
    expect(seller).toEqual(["tasks", "deals", "processes", "submit", "audit", "demo"]);
    expect(seller).not.toContain("all");
  });
});
