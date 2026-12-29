import type { NextRequest } from "next/server";
import { askCrm } from "@/lib/crm";

export async function GET(request: NextRequest, context: { params: Promise<{ slug: string }> }) {
  const { slug } = await context.params;
  const visitor = request.cookies.get("dn_visitor")?.value;
  return askCrm(request, `/public/posts/${encodeURIComponent(slug)}/engagement`, {
    headers: visitor ? { "X-Visitor": visitor } : undefined,
  });
}
