export function WarningStrip({ children }: { children: React.ReactNode }) {
  return (
    <div role="alert" className="rounded-[14px] border border-warning/40 bg-warning-bg px-4 py-3 text-sm text-warning">
      {children}
    </div>
  );
}

export function ErrorStrip({ children }: { children: React.ReactNode }) {
  return (
    <div role="alert" className="rounded-[14px] border border-danger/40 bg-danger-bg px-4 py-3 text-sm text-danger">
      {children}
    </div>
  );
}
