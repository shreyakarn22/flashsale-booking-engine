import type { NextConfig } from "next";

const backendUrl = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  // Playwright runs its own dev server in a separate folder, so it never
  // fights with `npm run dev` over the lock.
  distDir: process.env.NEXT_DIST_DIR ?? ".next",
  cacheComponents: true,
  partialPrefetching: true,
  // Dev proxy: the browser calls /api/..., Next.js forwards to the backend.
  // No CORS change is needed on the backend.
  async rewrites() {
    // `fallback`: checked after the app's own routes, so the streaming route
    // handler for the seat stream (src/app/api/shows/[id]/seats/stream) wins.
    // A plain array would run before dynamic routes and buffer the stream.
    return { fallback: [{ source: "/api/:path*", destination: `${backendUrl}/:path*` }] };
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
