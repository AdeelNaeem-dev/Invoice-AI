export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

export class ApiError extends Error {
  status: number;
  warnings: string[];

  constructor(message: string, status: number, warnings: string[] = []) {
    super(message);
    this.status = status;
    this.warnings = warnings;
  }
}

/** FastAPI returns `detail` as a string, an object, or a list of validation errors. */
export function toApiError(status: number, body: unknown): ApiError {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return new ApiError(detail, status);
  if (Array.isArray(detail)) {
    const text = detail.map((d) => `${d.loc?.at(-1) ?? "input"}: ${d.msg}`).join("; ");
    return new ApiError(text, status);
  }
  if (detail && typeof detail === "object") {
    const { message, warnings } = detail as { message?: string; warnings?: string[] };
    return new ApiError(message ?? "Request failed", status, warnings);
  }
  return new ApiError(`Request failed (${status})`, status);
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(API_URL + path, {
      cache: "no-store",
      ...init,
      headers: typeof init?.body === "string" ? { "Content-Type": "application/json" } : undefined,
    });
  } catch {
    throw new ApiError("Cannot reach the API. Is the backend running?", 0);
  }
  // The hosted sign-in has run out.
  // A full page load on purpose: it drops everything fetched while signed in.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  if (response.status === 401) window.location.assign("/login");
  if (!response.ok) throw toApiError(response.status, await response.json().catch(() => null));
  return (response.status === 204 ? undefined : await response.json()) as T;
}
