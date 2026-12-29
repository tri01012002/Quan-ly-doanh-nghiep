import { randomUUID } from "node:crypto";
import type { NextRequest } from "next/server";
import { getPostsByLang } from "@/data/posts";
import { askCrm, failure } from "@/lib/crm";
import { SUPPORTED_LANGS } from "@/lib/i18n";

export async function PUT(request: NextRequest, context: { params: Promise<{ slug: string }> }) {
  const { slug } = await context.params;
  if (!SUPPORTED_LANGS.some((lang) => getPostsByLang(lang).some((p) => p.translation.slug === slug))) {
    return failure(404, "not_found", "No such article");
  }
  const known = request.cookies.get("dn_visitor")?.value;
  const visitor = known && known.length >= 16 ? known : randomUUID();
  const answer = await askCrm(request, `/public/posts/${encodeURIComponent(slug)}/engagement/like`, {
    method: "PUT",
    headers: { "X-Visitor": visitor },
  });
  if (visitor !== known && answer.ok) {
    answer.cookies.set("dn_visitor", visitor, { httpOnly: true, sameSite: "lax", maxAge: 365 * 86_400, path: "/" });
  }
  return answer;
}
