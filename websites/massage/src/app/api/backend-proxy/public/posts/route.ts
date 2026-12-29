import { NextRequest, NextResponse } from "next/server";
import { POST_CATEGORIES, getPostsByLang } from "@/data/posts";
import { resolveLang } from "@/lib/i18n";

export async function GET(request: NextRequest) {
  const sp = request.nextUrl.searchParams;
  const lang = resolveLang(sp.get("lang"));
  const page = Math.max(1, Number(sp.get("page") || 1) || 1);
  const limit = Math.min(50, Math.max(1, Number(sp.get("limit") || 12) || 12));
  const q = (sp.get("q") || "").trim().toLowerCase();
  const category = (sp.get("category") || "").trim().toLowerCase();

  let items = getPostsByLang(lang);
  if (category) {
    items = items.filter((p) => p.categorySlug === category);
  }
  if (q) {
    items = items.filter(
      (p) =>
        p.translation.title.toLowerCase().includes(q) ||
        p.translation.excerpt.toLowerCase().includes(q)
    );
  }

  const total = items.length;
  const totalPages = Math.max(1, Math.ceil(total / limit));
  const start = (page - 1) * limit;
  const paged = items.slice(start, start + limit);

  return NextResponse.json({
    success: true,
    data: {
      items: paged,
      pagination: { page, limit, total, totalPages },
      filters: { categories: POST_CATEGORIES },
    },
  });
}
