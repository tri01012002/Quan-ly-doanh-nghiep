import type {
  Availability,
  BookingPayload,
  BookingResult,
  ConsultationPayload,
  LangCode,
  LivePrices,
  PostCategory,
  PostItem,
  ServiceItem,
  ServiceMenuEntry,
} from "@/types/spa";

const API_BASE = "/api/backend-proxy";

/** An answer that is not a success, with the server's code: slot_taken, form_invalid, offline... */
export class ApiError extends Error {
  constructor(message: string, readonly code: string, readonly fields: Record<string, string> = {}) {
    super(message);
  }
}

async function requestJson<T>(
  path: string,
  options?: RequestInit & { query?: Record<string, string | number | undefined> }
): Promise<T> {
  const url = new URL(`${API_BASE}${path}`, typeof window !== "undefined" ? window.location.origin : "http://localhost:3000");
  if (options?.query) {
    for (const [key, value] of Object.entries(options.query)) {
      if (value !== undefined && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
  }
  const { query: _query, ...init } = options ?? {};
  const res = await fetch(url.pathname + url.search, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init.headers ?? {}),
    },
  });
  const data = (await res.json().catch(() => ({}))) as T & {
    error?: string;
    code?: string;
    details?: { fields?: Record<string, string> } | null;
  };
  if (!res.ok) {
    throw new ApiError(data.error || `Request failed (${res.status})`, data.code || "unknown", data.details?.fields ?? {});
  }
  return data;
}

export const publicApi = {
  getPrices: () => requestJson<{ success: boolean; data: LivePrices }>("/public/prices"),

  getAvailability: (options: number[], guests: number, day: string, signal?: AbortSignal) =>
    requestJson<{ success: boolean; data: Availability }>(
      `/public/availability?${new URLSearchParams([
        ...options.map((id) => ["option", String(id)]),
        ["guests", String(guests)],
        ["day", day],
      ])}`,
      { signal }
    ),

  getServicesMenu: (lang: LangCode) =>
    requestJson<{ success: boolean; data: ServiceMenuEntry[] }>("/public/pages/services/menu", {
      query: { lang },
    }),

  getServices: (lang: LangCode, q?: string, signal?: AbortSignal) =>
    requestJson<{ success: boolean; data: ServiceItem[] }>("/public/services", {
      query: { lang, q },
      signal,
    }),

  getPosts: (
    lang: LangCode,
    params?: { page?: number; limit?: number; q?: string; category?: string }
  ) =>
    requestJson<{
      success: boolean;
      data: {
        items: PostItem[];
        pagination: { page: number; limit: number; total: number; totalPages: number };
        filters: { categories: PostCategory[] };
      };
    }>("/public/posts", {
      query: {
        lang,
        page: params?.page ?? 1,
        limit: params?.limit ?? 12,
        q: params?.q,
        category: params?.category,
      },
    }),

  getSearchSuggest: (lang: LangCode, q: string, limit = 8, signal?: AbortSignal) =>
    requestJson<{
      success: boolean;
      data: {
        keywords: Array<{ term: string }>;
        services: Array<{ serviceId: number; score: number }>;
      };
    }>("/public/search/suggest", {
      query: { lang, q, limit },
      signal,
    }),

  createBooking: (payload: BookingPayload, idempotencyKey: string) =>
    requestJson<{ success: boolean; data: BookingResult }>(
      "/public/bookings",
      {
        method: "POST",
        body: JSON.stringify(payload),
        headers: { "Idempotency-Key": idempotencyKey },
      }
    ),

  createConsultation: (payload: ConsultationPayload, idempotencyKey: string) =>
    requestJson<{ success: boolean; data: { leadId: string } }>("/public/leads/consultation", {
      method: "POST",
      body: JSON.stringify(payload),
      headers: { "Idempotency-Key": idempotencyKey },
    }),

  getPostEngagement: (slug: string) =>
    requestJson<{ success: boolean; data: { likes: number; liked: boolean } }>(
      `/public/posts/${encodeURIComponent(slug)}/engagement`
    ),

  togglePostLike: (slug: string, liked: boolean) =>
    requestJson<{ success: boolean; data: { likes: number; liked: boolean } }>(
      `/public/posts/${encodeURIComponent(slug)}/engagement/like`,
      {
        method: "PUT",
        body: JSON.stringify({ liked }),
      }
    ),
};
