const STEPS = ["Queue", "Seats", "Pay", "Ticket"];

/** The 4-step progress bar on booking routes. `current` is 1-based. */
export function Stepper({ current }: { current: number }) {
  return (
    <ol className="flex items-center gap-2 text-sm" aria-label="Booking steps">
      {STEPS.map((name, i) => {
        const n = i + 1;
        const done = n < current;
        const active = n === current;
        return (
          <li
            key={name}
            aria-current={active ? "step" : undefined}
            className={`flex items-center gap-2 ${active ? "text-text" : done ? "text-success" : "text-faint"}`}
          >
            <span
              className={`inline-flex h-6 w-6 items-center justify-center rounded-full text-xs font-semibold ${
                active
                  ? "bg-accent text-bg"
                  : done
                    ? "bg-success-bg text-success"
                    : "bg-surface-2 text-faint"
              }`}
            >
              {done ? "✓" : n}
            </span>
            {name}
          </li>
        );
      })}
    </ol>
  );
}
