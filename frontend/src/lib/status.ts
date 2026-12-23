import type { ShowOut } from "@/api/types";
import { formatOpens } from "./time";

export type Tone = "accent" | "warning" | "success" | "neutral";
export type Action = "join" | "book" | "notify" | "sold_out";

export interface StatusView {
  label: string;
  tone: Tone;
  live: boolean;
  action: Action;
  ctaLabel: string;
}

const count = new Intl.NumberFormat("en-IN");

// One place that maps the API's status to what the UI shows.
export function statusView(
  show: Pick<ShowOut, "status" | "waiting_count" | "sale_opens_at">,
  now: Date,
): StatusView {
  switch (show.status) {
    case "queue":
      return {
        label:
          show.waiting_count === null
            ? "Queue live"
            : `Queue live · ${count.format(show.waiting_count)} waiting`,
        tone: "accent",
        live: true,
        action: "join",
        ctaLabel: "Join queue",
      };
    case "filling_fast":
      return { label: "Filling fast", tone: "warning", live: false, action: "book", ctaLabel: "Book tickets" };
    case "on_sale":
      return { label: "On sale", tone: "success", live: false, action: "book", ctaLabel: "Book tickets" };
    case "opens_at":
      return {
        label: formatOpens(show.sale_opens_at, now),
        tone: "neutral",
        live: false,
        action: "notify",
        ctaLabel: "Notify me",
      };
    case "sold_out":
      return { label: "Sold out", tone: "neutral", live: false, action: "sold_out", ctaLabel: "Sold out" };
  }
}
