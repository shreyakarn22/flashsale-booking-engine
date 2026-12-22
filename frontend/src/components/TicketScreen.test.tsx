import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import type { Apis } from "@/api/interfaces";
import { createMockApis } from "@/api/mock";
import type { BookingOut } from "@/api/types";
import { renderWithApis } from "@/test-utils";
import { TicketScreen } from "./TicketScreen";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

const booking: BookingOut = {
  id: "11111111-1111-4111-8111-111111111111",
  show_id: 1,
  seat_id: 1,
  user_id: "u-test0001",
  status: "confirmed",
  payment_id: "22222222-2222-4222-8222-222222222222",
  match: {
    show_id: 1,
    name: "Mumbai vs Chennai",
    home_team: "MI",
    away_team: "CSK",
    starts_at: "2026-12-23T14:00:00Z",
    venue_name: "Wankhede Stadium",
    city: "Mumbai",
  },
  seats: [
    { booking_id: "11111111-1111-4111-8111-111111111111", seat_id: 2, seat_no: "N.L-A2", tier: "t", block_code: "N.L", stand_name: "North Pavilion", level: "lower", row_label: "A", seat_number: 2 },
    { booking_id: "11111111-1111-4111-8111-111111111111", seat_id: 1, seat_no: "N.L-A1", tier: "t", block_code: "N.L", stand_name: "North Pavilion", level: "lower", row_label: "A", seat_number: 1 },
    { booking_id: "11111111-1111-4111-8111-111111111111", seat_id: 9, seat_no: "N.L-B1", tier: "t", block_code: "N.L", stand_name: "North Pavilion", level: "lower", row_label: "B", seat_number: 1 },
  ],
  total_paise: 612000,
  qr_payload: "11111111-1111-4111-8111-111111111111",
};
const apisWith = (get: Apis["bookings"]["get"]): Partial<Apis> => ({ ...createMockApis(), bookings: { get } });

describe("TicketScreen", () => {
  it("lists every seat in order, the server total, the booking id, and a QR", async () => {
    renderWithApis(<TicketScreen id={booking.id} />, apisWith(async () => booking));
    expect(await screen.findByRole("heading", { name: "You're going!" })).toBeInTheDocument();
    expect(screen.getByText("Booking confirmed. Show this QR code at the gate.")).toBeInTheDocument();
    const seats = screen.getByRole("list", { name: "Your seats" });
    expect(within(seats).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Row A · Seat 1",
      "Row A · Seat 2",
      "Row B · Seat 1",
    ]);
    expect(screen.getByText("North Pavilion · Lower")).toBeInTheDocument();
    expect(screen.getByText("₹6,120")).toBeInTheDocument();
    expect(screen.getByText(booking.id)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Ticket QR code" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to matches" })).toHaveAttribute("href", "/");
  });

  it("Add to calendar downloads an .ics", async () => {
    const user = userEvent.setup();
    const create = vi.fn(() => "blob:x");
    Object.assign(URL, { createObjectURL: create, revokeObjectURL: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    renderWithApis(<TicketScreen id={booking.id} />, apisWith(async () => booking));
    await user.click(await screen.findByRole("button", { name: "Add to calendar" }));
    expect(create).toHaveBeenCalledTimes(1);
    const blob = (create.mock.calls[0] as unknown as [Blob])[0];
    expect(blob.type).toContain("text/calendar");
    expect(await blob.text()).toContain("SUMMARY:Mumbai vs Chennai");
    expect(click).toHaveBeenCalled();
    click.mockRestore();
  });

  it("a missing booking says so", async () => {
    renderWithApis(
      <TicketScreen id="nope" />,
      apisWith(async () => {
        throw new ApiError("nope", 404, "booking_not_found");
      }),
    );
    await waitFor(() => expect(screen.getByText("Booking not found")).toBeInTheDocument());
  });
});
