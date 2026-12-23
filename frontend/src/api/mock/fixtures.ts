// Sample data shaped exactly like the real API (copied from the C0 seed).
// Only used by the mock API implementations and by tests.
import type { BlockOut, QueueStatsOut, ShowDetailOut, ShowOut } from "../types";

const base = {
  seats_total: 500,
  sale_opens_at: null,
  waiting_count: null,
  layout_key: "ipl-bowl",
} as const;

export const MOCK_SHOWS: ShowOut[] = [
  {
    ...base,
    id: 1,
    name: "Mumbai vs Chennai",
    venue_name: "Wankhede Stadium",
    starts_at: "2026-12-23T14:00:00Z",
    seats_available: 386,
    seats_left: 386,
    city: "Mumbai",
    home_team: "MI",
    away_team: "CSK",
    status: "queue",
    min_all_in_paise: 165000,
    max_all_in_paise: 764500,
    waiting_count: 4210,
  },
  {
    ...base,
    id: 2,
    name: "Bengaluru vs Kolkata",
    venue_name: "M. Chinnaswamy Stadium",
    starts_at: "2026-12-24T10:00:00Z",
    seats_available: 75,
    seats_left: 75,
    city: "Bengaluru",
    home_team: "RCB",
    away_team: "KKR",
    status: "filling_fast",
    min_all_in_paise: 198000,
    max_all_in_paise: 917400,
  },
  {
    ...base,
    id: 3,
    name: "Chennai vs Rajasthan",
    venue_name: "M. A. Chidambaram Stadium",
    starts_at: "2026-12-26T14:00:00Z",
    seats_available: 500,
    seats_left: 500,
    city: "Chennai",
    home_team: "CSK",
    away_team: "RR",
    status: "opens_at",
    sale_opens_at: "2026-12-26T00:30:00Z",
    min_all_in_paise: 148500,
    max_all_in_paise: 688050,
  },
  {
    ...base,
    id: 4,
    name: "Mumbai vs Delhi",
    venue_name: "Wankhede Stadium",
    starts_at: "2026-12-28T14:00:00Z",
    seats_available: 500,
    seats_left: 500,
    city: "Mumbai",
    home_team: "MI",
    away_team: "DC",
    status: "on_sale",
    min_all_in_paise: 165000,
    max_all_in_paise: 764500,
  },
  {
    ...base,
    id: 5,
    name: "Bengaluru vs Hyderabad",
    venue_name: "M. Chinnaswamy Stadium",
    starts_at: "2026-12-30T14:00:00Z",
    seats_available: 0,
    seats_left: 0,
    city: "Bengaluru",
    home_team: "RCB",
    away_team: "SRH",
    status: "sold_out",
    min_all_in_paise: 198000,
    max_all_in_paise: 917400,
  },
  {
    ...base,
    id: 6,
    name: "Chennai vs Gujarat",
    venue_name: "M. A. Chidambaram Stadium",
    starts_at: "2026-12-31T10:00:00Z",
    seats_available: 500,
    seats_left: 500,
    city: "Chennai",
    home_team: "CSK",
    away_team: "GT",
    status: "on_sale",
    min_all_in_paise: 148500,
    max_all_in_paise: 688050,
  },
];

function block(
  block_code: string,
  stand_name: string,
  level: "lower" | "upper",
  rupees: number,
  seats_left: number,
  best: number,
  avg: number,
): BlockOut {
  return {
    block_code,
    stand_name,
    level,
    price_paise: rupees * 100,
    fee_paise: rupees * 10,
    seats_left,
    best_view_score: best,
    avg_view_score: avg,
  };
}

export const MOCK_BLOCKS: BlockOut[] = [
  block("N.L", "North Pavilion", "lower", 6950, 41, 98, 90),
  block("N.U", "North Pavilion", "upper", 4500, 41, 97, 94),
  block("NE.L", "North-East", "lower", 2500, 42, 82, 78),
  block("NE.U", "North-East", "upper", 1500, 42, 79, 76),
  block("SE.L", "South-East", "lower", 2500, 42, 82, 78),
  block("SE.U", "South-East", "upper", 1500, 42, 79, 76),
  block("S.L", "South Stand", "lower", 3500, 41, 92, 84),
  block("S.U", "South Stand", "upper", 2500, 41, 91, 88),
  block("SW.L", "South-West", "lower", 2500, 42, 82, 78),
  block("SW.U", "South-West", "upper", 1500, 42, 79, 76),
  block("NW.L", "North-West", "lower", 2500, 42, 82, 78),
  block("NW.U", "North-West", "upper", 1500, 42, 79, 76),
];

export function mockDetail(show: ShowOut): ShowDetailOut {
  return { ...show, booking_fee_bps: 1000, blocks: MOCK_BLOCKS };
}

export const MOCK_STATS: QueueStatsOut = {
  waiting_count: 4210,
  admit_per_second: 10,
};
