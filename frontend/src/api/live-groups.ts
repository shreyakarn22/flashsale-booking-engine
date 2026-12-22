// Which API groups talk to the real backend. Set NEXT_PUBLIC_LIVE_GROUPS to a
// comma list; every group not listed uses its mock.
export const API_GROUPS = [
  "shows",
  "queue-stats",
  "seats",
  "queue",
  "holds",
  "payments",
  "bookings",
] as const;
export type ApiGroup = (typeof API_GROUPS)[number];

export const DEFAULT_LIVE_GROUPS: readonly ApiGroup[] = [
  "shows",
  "queue-stats",
  "queue",
  "seats",
  "holds",
  "payments",
  "bookings",
];

export function parseLiveGroups(raw: string | undefined): Set<ApiGroup> {
  if (raw === undefined) return new Set(DEFAULT_LIVE_GROUPS);
  const wanted = raw.split(",").map((s) => s.trim());
  return new Set(API_GROUPS.filter((g) => wanted.includes(g)));
}

export function pick<T>(group: ApiGroup, live: Set<ApiGroup>, liveImpl: T, mockImpl: T): T {
  return live.has(group) ? liveImpl : mockImpl;
}
