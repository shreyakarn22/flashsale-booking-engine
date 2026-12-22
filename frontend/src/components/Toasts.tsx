"use client";

import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

export interface ToastAction {
  label: string;
  onClick: () => void;
}
interface ToastItem {
  id: number;
  message: string;
  action?: ToastAction;
}
interface ToastApi {
  push: (message: string, action?: ToastAction) => void;
}

const ToastContext = createContext<ToastApi | null>(null);
const SHOW_MS = 7000;
let nextId = 1;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const dismiss = useCallback((id: number) => setItems((l) => l.filter((t) => t.id !== id)), []);
  const push = useCallback(
    (message: string, action?: ToastAction) => {
      const id = nextId++;
      // The same message twice (two ways of noticing one event) shows once.
      setItems((l) =>
        l.some((t) => t.message === message && !t.action && !action)
          ? l
          : [...l.slice(-2), { id, message, action }],
      );
      setTimeout(() => dismiss(id), SHOW_MS);
    },
    [dismiss],
  );
  const api = useMemo(() => ({ push }), [push]);
  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        role="status"
        aria-live="polite"
        className="pointer-events-none fixed inset-x-0 bottom-5 z-50 flex flex-col items-center gap-2 px-4"
      >
        {items.map((t) => (
          <div
            key={t.id}
            className="pop pointer-events-auto flex max-w-[520px] items-center gap-3 rounded-[14px] border border-line-strong bg-surface-3 px-4 py-3 text-sm shadow-lg"
          >
            <span>{t.message}</span>
            {t.action && (
              <button
                type="button"
                onClick={() => {
                  t.action?.onClick();
                  dismiss(t.id);
                }}
                className="inline-flex min-h-11 cursor-pointer items-center rounded-xl bg-accent px-3 text-[13px] font-bold text-bg"
              >
                {t.action.label}
              </button>
            )}
            <button
              type="button"
              aria-label="Dismiss"
              onClick={() => dismiss(t.id)}
              className="inline-flex h-11 w-8 cursor-pointer items-center justify-center text-muted"
            >
              ×
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToasts(): ToastApi {
  const api = useContext(ToastContext);
  if (!api) throw new Error("useToasts must be used inside <ToastProvider>");
  return api;
}
