import { NextRequest, NextResponse } from "next/server";
import { getPostsByLang } from "@/data/posts";
import { getServicesByLang } from "@/data/services";
import { resolveLang } from "@/lib/i18n";

export async function GET(request: NextRequest) {
  const sp = request.nextUrl.searchParams;
  const lang = resolveLang(sp.get("lang"));
  const q = (sp.get("q") || "").trim().toLowerCase();
  const limit = Math.min(20, Math.max(1, Number(sp.get("limit") || 8) || 8));

  const services = getServicesByLang(lang);
  const posts = getPostsByLang(lang);

  if (!q) {
    return NextResponse.json({
      success: true,
      data: {
        keywords: services.slice(0, limit).map((s) => ({ term: s.name })),
        services: services.slice(0, limit).map((s, idx) => ({
          serviceId: s.id,
          score: 100 - idx,
        })),
      },
    });
  }

  const scoredServices = services
    .map((s) => {
      const name = s.name.toLowerCase();
      const desc = s.description.toLowerCase();
      let score = 0;
      if (name.startsWith(q)) score += 100;
      else if (name.includes(q)) score += 70;
      if (s.key.toLowerCase().includes(q)) score += 40;
      if (desc.includes(q)) score += 25;
      return { serviceId: s.id, term: s.name, score };
    })
    .filter((x) => x.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, limit);

  const keywordSet = new Set<string>(scoredServices.map((s) => s.term));
  for (const post of posts) {
    if (keywordSet.size >= limit) break;
    if (
      post.translation.title.toLowerCase().includes(q) ||
      post.translation.excerpt.toLowerCase().includes(q)
    ) {
      keywordSet.add(post.translation.title);
    }
  }

  return NextResponse.json({
    success: true,
    data: {
      keywords: Array.from(keywordSet)
        .slice(0, limit)
        .map((term) => ({ term })),
      services: scoredServices.map(({ serviceId, score }) => ({
        serviceId,
        score,
      })),
    },
  });
}
