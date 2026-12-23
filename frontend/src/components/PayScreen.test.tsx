import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import type { Apis, PaymentsApi } from "@/api/interfaces";
import { createMockApis } from "@/api/mock";
import { saveHold } from "@/lib/holdStore";
import { formatInr } from "@/lib/money";
import { renderWithApis } from "@/test-utils";
import { PayScreen } from "./PayScreen";

const push = vi.fn();
const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace }) }));

beforeEach(() => {
  push.mockClear();
  replace.mockClear();
  localStorage.clear();
  sessionStorage.clear();
});

async function withHold() {
  const apis = createMockApis();
  const { hold } = await apis.holds.create({ showId: 1, seatIds: [1, 2], userId: "u-test0001", idempotencyKey: "h1" });
  saveHold(1, {
    token: hold.token,
    seatIds: hold.seat_ids,
    expiresAtMs: Date.parse(hold.expires_at),
    offsetMs: 0,
    createdAtMs: Date.now(),
  });
  return { apis, hold };
}

const withPayments = (apis: Apis, payments: PaymentsApi) => ({ ...apis, payments }) as Apis;
const goesToTicket = () => expect.stringMatching(/^\/bookings\/.+/);

describe("PayScreen", () => {
  it("says there are no held seats when there is no hold", async () => {
    renderWithApis(<PayScreen id={1} />);
    expect(await screen.findByText("You have no held seats for this match.")).toBeInTheDocument();
  });

  it("creates the payment when the page opens and shows the server's exact amount before paying", async () => {
    const { apis } = await withHold();
    const create = vi.fn(apis.payments.create);
    const mockComplete = vi.fn(apis.payments.mockComplete);
    renderWithApis(<PayScreen id={1} />, withPayments(apis, { ...apis.payments, create, mockComplete }));

    const button = await screen.findByRole("button", { name: /^Pay ₹/ });
    expect(create).toHaveBeenCalledTimes(1);
    const created = await create.mock.results[0].value;
    expect(button).toHaveTextContent(`Pay ${formatInr(created.amount_paise)}`);
    expect(screen.getByText("Total").parentElement).toHaveTextContent(formatInr(created.amount_paise));
    expect(button).toBeEnabled();
    expect(screen.getByRole("region", { name: "Held for you" })).toBeInTheDocument();
    expect(screen.getByRole("timer")).toBeInTheDocument();
    // Nothing is charged until Pay is pressed.
    expect(mockComplete).not.toHaveBeenCalled();
    expect(replace).not.toHaveBeenCalled();
  });

  it("while the seat map loads, the held card is a skeleton, not an empty card with a 0 total", async () => {
    const { apis } = await withHold();
    const seats = { map: () => new Promise<never>(() => {}) };
    renderWithApis(<PayScreen id={1} />, { ...apis, seats });
    expect(await screen.findByRole("status", { name: "Loading your held seats" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Held for you" })).toBeNull();
  });

  it("while the payment is being created, the total is a skeleton", async () => {
    const { apis } = await withHold();
    const payments = { ...apis.payments, create: () => new Promise<never>(() => {}) };
    renderWithApis(<PayScreen id={1} />, withPayments(apis, payments));
    expect(await screen.findByRole("status", { name: "Getting your total" })).toBeInTheDocument();
  });

  it("success: Pay completes the attempt and goes to the ticket page", async () => {
    const user = userEvent.setup();
    const { apis } = await withHold();
    renderWithApis(<PayScreen id={1} />, apis);
    await user.click(await screen.findByRole("button", { name: /^Pay ₹/ }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith(goesToTicket()), { timeout: 5000 });
  });

  it("fail demo: banner and Retry with the server amount; Retry repeats the same key and body and succeeds on the same payment", async () => {
    const user = userEvent.setup();
    const { apis } = await withHold();
    const create = vi.fn(apis.payments.create);
    renderWithApis(<PayScreen id={1} />, withPayments(apis, { ...apis.payments, create }));

    const demo = await screen.findByRole("checkbox", { name: "Demo: make this payment fail" });
    await screen.findByRole("button", { name: /^Pay ₹/ });
    await user.click(demo);
    await user.click(screen.getByRole("button", { name: /^Pay ₹/ }));

    const banner = await screen.findByRole("alert", {}, { timeout: 5000 });
    expect(banner).toHaveTextContent("Payment didn't go through");
    expect(banner).toHaveTextContent("You haven't been charged");
    expect(banner).toHaveTextContent(/still held for \d+:\d\d/);
    expect(banner).toHaveTextContent("same payment reference");
    const retry = await screen.findByRole("button", { name: /^Retry ₹/ });
    expect(retry).toBeEnabled();

    await user.click(demo); // untick
    await user.click(retry);
    await waitFor(() => expect(replace).toHaveBeenCalledWith(goesToTicket()), { timeout: 5000 });
    expect(create).toHaveBeenCalledTimes(2); // open + Retry
    expect(create.mock.calls[1][0]).toEqual(create.mock.calls[0][0]);
    const first = await create.mock.results[0].value;
    const second = await create.mock.results[1].value;
    expect(second.payment_id).toBe(first.payment_id);
  });

  it("a refresh reads the stored payment with GET (no second POST) and leaving charged nothing", async () => {
    const { apis } = await withHold();
    const create = vi.fn(apis.payments.create);
    const mockComplete = vi.fn(apis.payments.mockComplete);
    const payments = { ...apis.payments, create, mockComplete };
    const first = renderWithApis(<PayScreen id={1} />, withPayments(apis, payments));
    await screen.findByRole("button", { name: /^Pay ₹/ });
    first.unmount(); // leave the page
    renderWithApis(<PayScreen id={1} />, withPayments(apis, payments));
    await screen.findByRole("button", { name: /^Pay ₹/ });

    expect(create).toHaveBeenCalledTimes(1);
    expect(mockComplete).not.toHaveBeenCalled();
    const id = (await create.mock.results[0].value).payment_id;
    expect((await apis.payments.get(id)).attempts).toHaveLength(1);
  });

  it("a refresh after a failed payment restores the failure banner and Retry, not a plain Pay, with no new attempt", async () => {
    const user = userEvent.setup();
    const { apis } = await withHold();
    const first = renderWithApis(<PayScreen id={1} />, apis);
    await user.click(await screen.findByLabelText(/Demo: make this payment fail/));
    await user.click(await screen.findByRole("button", { name: /^Pay ₹/ }));
    expect(await screen.findByText("Payment didn't go through", undefined, { timeout: 5000 })).toBeInTheDocument();
    first.unmount();

    const create = vi.fn(apis.payments.create);
    renderWithApis(<PayScreen id={1} />, withPayments(apis, { ...apis.payments, create }));
    expect(await screen.findByText("Payment didn't go through", undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Retry ₹/ })).toBeEnabled();
    expect(create).not.toHaveBeenCalled();
  });

  it("the sweeper failed the attempt while the page was open: Pay still succeeds (re-POST, then complete)", async () => {
    const user = userEvent.setup();
    const { apis } = await withHold();
    const create = vi.fn(apis.payments.create);
    const payments = { ...apis.payments, create };
    renderWithApis(<PayScreen id={1} />, withPayments(apis, payments));
    const button = await screen.findByRole("button", { name: /^Pay ₹/ });
    const created = await create.mock.results[0].value;
    // 120 s pass: the backend fails the pending attempt.
    const attempt = (await apis.payments.get(created.payment_id)).attempts[0];
    await apis.payments.mockComplete(attempt.id, "fail");

    await user.click(button);
    await waitFor(() => expect(replace).toHaveBeenCalledWith(goesToTicket()), { timeout: 5000 });
    expect(create).toHaveBeenCalledTimes(2);
    expect(create.mock.calls[1][0]).toEqual(create.mock.calls[0][0]);
  });

  it("needs_refund: shows the refund message and no Retry", async () => {
    const user = userEvent.setup();
    const { apis } = await withHold();
    const payments: PaymentsApi = {
      ...apis.payments,
      get: async (id) => {
        const p = await apis.payments.get(id);
        return p.attempts.some((a) => a.status !== "pending") ? { ...p, status: "needs_refund" } : p;
      },
    };
    renderWithApis(<PayScreen id={1} />, withPayments(apis, payments));
    await user.click(await screen.findByRole("button", { name: /^Pay ₹/ }));
    expect(
      await screen.findByText("Someone else got a seat first. You won't be charged; this booking will be refunded.", {}, { timeout: 5000 }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Retry/ })).not.toBeInTheDocument();
    expect(replace).not.toHaveBeenCalled();
  });

  it("keeps polling while the payment is pending and never sends a second charge", async () => {
    const user = userEvent.setup();
    const { apis } = await withHold();
    const create = vi.fn(apis.payments.create);
    const mockComplete = vi.fn(async () => {}); // the gateway never answers
    renderWithApis(<PayScreen id={1} />, withPayments(apis, { ...apis.payments, create, mockComplete }));
    await user.click(await screen.findByRole("button", { name: /^Pay ₹/ }));
    expect(await screen.findByRole("button", { name: "Processing…" })).toBeDisabled();
    expect(create).toHaveBeenCalledTimes(1);
    expect(mockComplete).toHaveBeenCalledTimes(1);
  });

  it("a lost hold (seats no longer held in the seat map) returns to the block with the toast", async () => {
    const { apis, hold } = await withHold();
    await apis.holds.release(hold.token); // the server dropped it; the browser does not know
    renderWithApis(<PayScreen id={1} />, apis);
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/matches/1/book"), { timeout: 5000 });
    expect(await screen.findByText("Your 5-minute hold ended, so the seats went back on sale.")).toBeInTheDocument();
  });

  it("a lost hold is still noticed while the payment is only prepared (not paid)", async () => {
    const { apis, hold } = await withHold();
    renderWithApis(<PayScreen id={1} />, apis);
    await screen.findByRole("button", { name: /^Pay ₹/ });
    await apis.holds.release(hold.token);
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/matches/1/book"), { timeout: 7000 });
  });

  it("a 410 from POST /payments on open returns to the block with the toast", async () => {
    const { apis } = await withHold();
    const payments: PaymentsApi = {
      ...apis.payments,
      create: async () => {
        throw new ApiError("gone", 410, "hold_expired");
      },
    };
    renderWithApis(<PayScreen id={1} />, withPayments(apis, payments));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/matches/1/book"), { timeout: 5000 });
  });

  it("a 503 on open shows an error and a Try again button that creates the payment", async () => {
    const user = userEvent.setup();
    const { apis } = await withHold();
    let fail = true;
    const payments: PaymentsApi = {
      ...apis.payments,
      create: async (i) => {
        if (fail) throw new ApiError("down", 503, "unavailable");
        return apis.payments.create(i);
      },
    };
    renderWithApis(<PayScreen id={1} />, withPayments(apis, payments));
    expect(await screen.findByText(/Payments are temporarily unavailable/)).toBeInTheDocument();
    fail = false;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("button", { name: /^Pay ₹/ })).toBeEnabled();
  });
});
