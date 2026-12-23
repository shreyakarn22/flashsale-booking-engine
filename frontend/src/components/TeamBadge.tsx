import { readableTextOn } from "@/lib/contrast";
import { teamColor } from "@/lib/teams";

export function TeamBadge({ code, size = 40 }: { code: string | null; size?: number }) {
  const bg = teamColor(code);
  return (
    <span
      className="inline-flex shrink-0 items-center justify-center rounded-xl text-xs font-bold"
      style={{ width: size, height: size, background: bg, color: readableTextOn(bg) }}
    >
      {code ?? "?"}
    </span>
  );
}
