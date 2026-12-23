// Live seat map (SSE) through Next.
//
// The generic `/api/*` rewrite in next.config.ts buffers an event stream: the
// browser offers gzip, Next compresses the proxied response, and nothing
// reaches the page until the buffer fills (measured: no event in 20 s, see
// docs/frontend/progress.md). A route handler wins over the rewrite for this
// one path and passes the backend's bytes through as they arrive.
const backendUrl = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

export async function GET(request: Request, ctx: { params: Promise<{ id: string }> }) {
  const { id } = await ctx.params;
  if (!/^\d+$/.test(id)) return new Response("Not found", { status: 404 });

  let upstream: Response;
  try {
    upstream = await fetch(`${backendUrl}/shows/${id}/seats/stream`, {
      headers: { Accept: "text/event-stream" },
      cache: "no-store",
      signal: request.signal, // the browser left: close the backend stream too
    });
  } catch {
    return new Response("Backend unreachable", { status: 502 });
  }
  if (!upstream.ok || !upstream.body) {
    // Pass 404 etc. through as they are; the client decides what to do.
    return new Response(upstream.body, { status: upstream.status, headers: { "Content-Type": upstream.headers.get("content-type") ?? "text/plain" } });
  }
  return new Response(upstream.body, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      // no-transform: nobody may compress (and so buffer) the stream.
      "Cache-Control": "no-cache, no-transform",
      "X-Accel-Buffering": "no",
    },
  });
}
