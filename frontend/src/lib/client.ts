// Sending forms from the browser to the Django API (through this site's /api/ path).
// Django checks a CSRF token on every POST: it is read from the csrftoken cookie.

export type FieldErrors = Record<string, string[]>;

export type PostResult<T> =
  | { ok: true; status: number; data: T }
  | { ok: false; status: number; errors: FieldErrors; detail?: string; code?: string };

function csrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

export async function post<T = unknown>(path: string, body: unknown, locale: string): Promise<PostResult<T>> {
  try {
    if (!csrfToken()) await fetch("/api/auth/csrf/", { credentials: "same-origin" });
    const response = await fetch(`/api/${path}`, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken(),
        "X-Language": locale,
      },
      body: JSON.stringify(body ?? {}),
    });
    const data = await response.json().catch(() => ({}));
    if (response.ok) return { ok: true, status: response.status, data: data as T };
    return { ok: false, status: response.status, errors: data.errors ?? {}, detail: data.detail, code: data.code };
  } catch {
    return { ok: false, status: 0, errors: {} };
  }
}

/** Only addresses inside this site are followed after signing in. */
export function safeNext(value: string | null | undefined): string | null {
  return value && value.startsWith("/") && !value.startsWith("//") && !value.startsWith("/\\") ? value : null;
}
