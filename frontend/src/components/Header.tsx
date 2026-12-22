import Link from "next/link";
import { Stepper } from "./Stepper";

interface HeaderProps {
  back?: { href: string; label: string };
  step?: number; // 1-4 on booking routes
}

export function Header({ back, step }: HeaderProps) {
  return (
    <header className="border-b border-line bg-header">
      <div className="mx-auto flex max-w-[1240px] flex-wrap items-center gap-4 px-6 py-3.5">
        {back && (
          <Link
            href={back.href}
            className="inline-flex min-h-11 items-center gap-1.5 text-sm text-muted no-underline hover:text-text"
          >
            <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M15 18l-6-6 6-6" />
            </svg>
            {back.label}
          </Link>
        )}
        {step !== undefined && <Stepper current={step} />}
        <Link
          href="/"
          className="ml-auto font-heading text-xl font-bold tracking-tight text-text no-underline"
        >
          flash<span className="text-accent">sale</span>
        </Link>
      </div>
    </header>
  );
}
