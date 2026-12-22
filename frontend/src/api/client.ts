// One small fetch wrapper. The browser calls /api/..., and the Next.js
// rewrite forwards that to the backend (see next.config.ts).
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null, // null: the request never got an answer
    readonly code: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export type ErrorKind = "not_found" | "unreachable" | "other";

export function errorKind(err: unknown): ErrorKind {
  if (!(err instanceof ApiError)) return "other";
  if (err.status === 404) return "not_found";
  if (err.status === null || err.status >= 500) return "unreachable";
  return "other";
}

type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

export async function apiFetch<T>(
  path: string,
  init?: RequestInit,
  fetchImpl: FetchLike = (i, o) => fetch(i, o),
): Promise<T> {
  let res: Response;
  try {
    res = await fetchImpl(`/api${path}`, init);
  } catch {
    throw new ApiError("Could not reach the server", null, "network_error");
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(
      body?.error?.message ?? `Request failed (${res.status})`,
      res.status,
      body?.error?.code ?? "http_error",
    );
  }
  return (await res.json()) as T;
}
