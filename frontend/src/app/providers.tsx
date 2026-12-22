"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { ApiProvider } from "@/api/context";
import { defaultApis } from "@/api";
import { errorKind } from "@/api/client";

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
  return (
    <QueryClientProvider client={client}>
      <ApiProvider apis={apis}>{children}</ApiProvider>
    </QueryClientProvider>
  );
}
