// One small fetch wrapper. The browser calls /api/..., and the Next.js
// rewrite forwards that to the backend (see next.config.ts).
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null, // null: the request never got an answer
    readonly code: string,
    readonly details: unknown = undefined, // e.g. { seat_ids: [...] } on a 409
    readonly retryAfterSeconds: number | null = null, // from Retry-After (429)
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

export interface ApiResult<T> {
  data: T;
  /** The response's Date header, used to correct for a wrong local clock. */
  serverDate: string | null;
}

export async function apiFetchWithMeta<T>(
  path: string,
  init?: RequestInit,
  fetchImpl: FetchLike = (i, o) => fetch(i, o),
): Promise<ApiResult<T>> {
  let res: Response;
  try {
    res = await fetchImpl(`/api${path}`, init);
  } catch {
    throw new ApiError("Could not reach the server", null, "network_error");
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const retry = Number(res.headers?.get?.("Retry-After"));
    throw new ApiError(
      body?.error?.message ?? `Request failed (${res.status})`,
      res.status,
      body?.error?.code ?? "http_error",
      body?.error?.details,
      Number.isFinite(retry) && retry > 0 ? retry : null,
    );
  }
  const serverDate = res.headers?.get?.("Date") ?? null;
  // 204 has no body.
  const data = res.status === 204 ? (undefined as T) : ((await res.json()) as T);
  return { data, serverDate };
}

export async function apiFetch<T>(
  path: string,
  init?: RequestInit,
  fetchImpl?: FetchLike,
): Promise<T> {
  return (await apiFetchWithMeta<T>(path, init, fetchImpl)).data;
}
