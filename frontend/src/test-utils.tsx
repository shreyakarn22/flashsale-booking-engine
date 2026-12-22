import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { ApiProvider } from "@/api/context";
import type { Apis } from "@/api/interfaces";
import { createMockApis } from "@/api/mock";
import { ToastProvider } from "@/components/Toasts";

export function renderWithApis(ui: ReactElement, apis: Partial<Apis> = {}) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ApiProvider apis={{ ...createMockApis(), ...apis }}>
        <ToastProvider>{ui}</ToastProvider>
      </ApiProvider>
    </QueryClientProvider>,
  );
}
