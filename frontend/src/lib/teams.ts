// Team colours are not in the API (it only sends short codes), so they live
// here. Unknown codes get a neutral grey.
export const FALLBACK_TEAM_COLOR = "#A3A9B6";

const TEAM_COLORS: Record<string, string> = {
  MI: "#2F6FD6",
  CSK: "#E7C04A",
  RCB: "#C93A3A",
  KKR: "#6B4FB3",
  RR: "#E0609B",
  DC: "#3B7FE0",
  SRH: "#F07A2A",
  GT: "#2C4A73",
};

export const TEAM_CODES = Object.keys(TEAM_COLORS);

export function teamColor(code: string | null): string {
  return (code && TEAM_COLORS[code]) || FALLBACK_TEAM_COLOR;
}
