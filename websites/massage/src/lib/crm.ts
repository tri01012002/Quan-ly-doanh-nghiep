import { NextResponse, type NextRequest } from "next/server";

const MAX_BODY = 10_000;

export function failure(status: number, code: string, error: string) {
  return NextResponse.json({ success: false, code, error }, { status, headers: { "Cache-Control": "no-store" } });
}

/**
 * Passes one request on to the CRM (spa/massage_website.py, address in DANAMA_BACKEND_URL) and its answer back.
 * When the CRM cannot be reached the visitor is told so: nothing is ever "received" that nobody will read.
 */
export async function askCrm(
  request: NextRequest,
  path: string,
  init: { method?: "GET" | "POST" | "PUT"; headers?: Record<string, string> } = {}
): Promise<NextResponse> {
  const base = process.env.DANAMA_BACKEND_URL?.trim().replace(/\/+$/, "");
  if (!base) return failure(503, "offline", "The booking system is not connected");
  const method = init.method ?? "GET";
  let body: string | undefined;
  if (method !== "GET") {
    body = await request.text();
    if (body.length > MAX_BODY) return failure(413, "form_invalid", "The form is too long");
  }
  const headers: Record<string, string> = { "Content-Type": "application/json", ...init.headers };
  const visitor = request.headers.get("x-forwarded-for");
  if (visitor) headers["X-Forwarded-For"] = visitor;
  try {
    const res = await fetch(`${base}${path}`, { method, headers, body, cache: "no-store", signal: AbortSignal.timeout(15_000) });
    return NextResponse.json(await res.json(), { status: res.status, headers: { "Cache-Control": "no-store" } });
  } catch {
    return failure(503, "offline", "The booking system did not answer");
  }
}
