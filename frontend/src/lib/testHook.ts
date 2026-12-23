// The Playwright test hook (window.__flashsaleApis). It is only for mock runs
// on a dev server, and can never be on in a production build.
export function shouldExposeTestHook(env: { NODE_ENV?: string; NEXT_PUBLIC_E2E?: string }): boolean {
  return env.NODE_ENV !== "production" && env.NEXT_PUBLIC_E2E === "1";
}
