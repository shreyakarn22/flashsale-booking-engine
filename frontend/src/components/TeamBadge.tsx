import { teamColor } from "@/lib/teams";

export function TeamBadge({ code, size = 40 }: { code: string | null; size?: number }) {
  return (
    <span
      className="inline-flex shrink-0 items-center justify-center rounded-xl text-xs font-bold text-bg"
      style={{ width: size, height: size, background: teamColor(code) }}
    >
      {code ?? "?"}
    </span>
  );
}
