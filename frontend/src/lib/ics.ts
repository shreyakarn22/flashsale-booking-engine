// A one-event iCalendar file (RFC 5545), built by hand: all times in UTC,
// CRLF line endings, long lines folded at 75 characters.
export const EVENT_HOURS = 4; // assumption: the API gives a start time only

export interface IcsInput {
  uid: string;
  title: string;
  startsAtIso: string;
  location: string;
  description: string;
  nowIso: string;
}

export function escapeIcsText(s: string): string {
  return s.replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\r?\n/g, "\\n");
}

function utc(iso: string): string {
  return new Date(iso).toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
}

function fold(line: string): string[] {
  const out: string[] = [];
  let rest = line;
  let limit = 75;
  while (rest.length > limit) {
    out.push((out.length ? " " : "") + rest.slice(0, limit));
    rest = rest.slice(limit);
    limit = 74; // continuation lines start with one space
  }
  out.push((out.length ? " " : "") + rest);
  return out;
}

export function buildIcs(i: IcsInput): string {
  const end = new Date(new Date(i.startsAtIso).getTime() + EVENT_HOURS * 3600_000).toISOString();
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//flashsale//booking//EN",
    "CALSCALE:GREGORIAN",
    "BEGIN:VEVENT",
    `UID:${i.uid}`,
    `DTSTAMP:${utc(i.nowIso)}`,
    `DTSTART:${utc(i.startsAtIso)}`,
    `DTEND:${utc(end)}`,
    `SUMMARY:${escapeIcsText(i.title)}`,
    `LOCATION:${escapeIcsText(i.location)}`,
    `DESCRIPTION:${escapeIcsText(i.description)}`,
    "END:VEVENT",
    "END:VCALENDAR",
  ];
  return lines.flatMap(fold).join("\r\n") + "\r\n";
}
