// Reading from the Django API on the server. The visitor's cookies are passed along,
// so Django knows who is signed in, and texts come back in the page's language.
import { getLocale } from "next-intl/server";
import { headers } from "next/headers";
import { notFound } from "next/navigation";
import { cache } from "react";

import type { Site } from "./types";

const DJANGO_URL = (process.env.DJANGO_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly data: unknown,
  ) {
    super(`The API answered ${status}`);
  }
}

type Query = Record<string, string | number | undefined>;

export async function apiGet<T>(path: string, query: Query = {}): Promise<T> {
  const url = new URL(`/api/${path}`, DJANGO_URL);
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== "") url.searchParams.set(key, String(value));
  }
  const [incoming, locale] = await Promise.all([headers(), getLocale()]);
  const response = await fetch(url, {
    headers: { Accept: "application/json", Cookie: incoming.get("cookie") ?? "", "X-Language": locale },
    cache: "no-store",
  });
  if (response.status === 404) notFound();
  if (!response.ok) throw new ApiError(response.status, await response.json().catch(() => null));
  return (await response.json()) as T;
}

/** Brand, stylist profile and who is signed in. Asked once per page render. */
export const getSite = cache(() => apiGet<Site>("site/"));

/** Like apiGet, but "not signed in" comes back as null instead of an error. */
export async function apiGetSignedIn<T>(path: string, query: Query = {}): Promise<T | null> {
  try {
    return await apiGet<T>(path, query);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}
