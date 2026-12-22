"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import { ApiProvider } from "@/api/context";
import { defaultApis } from "@/api";
import { errorKind } from "@/api/client";
import { shouldExposeTestHook } from "@/lib/testHook";
import { ToastProvider } from "@/components/Toasts";

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            // A missing match will not appear if we ask again.
            retry: (n, err) => errorKind(err) !== "not_found" && n < 1,
            refetchOnWindowFocus: false,
          },
        },
      }),
  );
  const [apis] = useState(defaultApis);
  // Test hook for Playwright (mock runs only): lets a test act as "someone
  // else" against the same in-browser mock backend. Off unless NEXT_PUBLIC_E2E=1,
  // and never in a production build.
  useEffect(() => {
    // The literal NODE_ENV check lets the bundler drop this whole block from a
    // production build; shouldExposeTestHook is the tested second lock.
    if (
      process.env.NODE_ENV !== "production" &&
      shouldExposeTestHook({ NODE_ENV: process.env.NODE_ENV, NEXT_PUBLIC_E2E: process.env.NEXT_PUBLIC_E2E })
    ) {
      (window as unknown as { __flashsaleApis?: unknown }).__flashsaleApis = apis;
    }
  }, [apis]);
  return (
    <QueryClientProvider client={client}>
      <ApiProvider apis={apis}>
        <ToastProvider>{children}</ToastProvider>
      </ApiProvider>
    </QueryClientProvider>
  );
}
