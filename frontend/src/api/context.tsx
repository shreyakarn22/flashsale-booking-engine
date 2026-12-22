"use client";

import { createContext, useContext, type ReactNode } from "react";
import type { Apis } from "./interfaces";

const ApiContext = createContext<Apis | null>(null);

export function ApiProvider({ apis, children }: { apis: Apis; children: ReactNode }) {
  return <ApiContext.Provider value={apis}>{children}</ApiContext.Provider>;
}

export function useApis(): Apis {
  const apis = useContext(ApiContext);
  if (!apis) throw new Error("useApis must be used inside <ApiProvider>");
  return apis;
}
