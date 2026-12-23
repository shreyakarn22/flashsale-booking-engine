// All times come from the API in UTC and are shown in India time.
const TZ = "Asia/Kolkata";

function parts(date: Date, opts: Intl.DateTimeFormatOptions) {
  const out: Record<string, string> = {};
  for (const p of new Intl.DateTimeFormat("en-IN", { timeZone: TZ, ...opts }).formatToParts(date)) {
    out[p.type] = p.value;
  }
  return out;
}

const DATE_OPTS: Intl.DateTimeFormatOptions = {
  weekday: "short",
  day: "numeric",
  month: "short",
};
const TIME_OPTS: Intl.DateTimeFormatOptions = {
  hour: "numeric",
  minute: "2-digit",
  hour12: true,
};

function dateText(date: Date): string {
  const p = parts(date, DATE_OPTS);
  return `${p.weekday} ${p.day} ${p.month}`;
}

function timeText(date: Date): string {
  const p = parts(date, TIME_OPTS);
  return `${p.hour}:${p.minute} ${p.dayPeriod.toUpperCase()}`;
}

export function formatMatchWhen(iso: string): string {
  const d = new Date(iso);
  return `${dateText(d)} · ${timeText(d)}`;
}

/** The Indian calendar day, "YYYY-MM-DD". */
export function istDayKey(iso: string | Date): string {
  return new Date(iso).toLocaleDateString("en-CA", { timeZone: TZ });
}

export function dayParts(iso: string): { dow: string; day: string } {
  const p = parts(new Date(iso), DATE_OPTS);
  return { dow: p.weekday, day: p.day };
}

export function formatOpens(saleOpensAt: string | null, now: Date): string {
  if (!saleOpensAt) return "Opens soon";
  const d = new Date(saleOpensAt);
  if (istDayKey(d) === istDayKey(now)) return `Opens ${timeText(d)} today`;
  return `Opens ${dateText(d)}, ${timeText(d)}`;
}
