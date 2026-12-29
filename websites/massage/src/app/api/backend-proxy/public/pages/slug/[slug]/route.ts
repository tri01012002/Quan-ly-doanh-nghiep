import { NextRequest, NextResponse } from "next/server";
import { findPolicyPage, getServiceDetailHtml } from "@/data/cms-pages";
import { findServiceBySlug } from "@/data/services";
import { resolveLang } from "@/lib/i18n";

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ slug: string }> }
) {
  const { slug } = await context.params;
  const lang = resolveLang(request.nextUrl.searchParams.get("lang"));
  const isVi = lang === "vi";

  const policy = findPolicyPage(slug);
  if (policy) {
    return NextResponse.json({
      success: true,
      data: {
        slug: policy.slug,
        kind: policy.kind,
        title: isVi ? policy.title.vi : policy.title.en,
        seoDescription: isVi ? policy.seoDescription.vi : policy.seoDescription.en,
        content: isVi ? policy.contentHtml.vi : policy.contentHtml.en,
      },
    });
  }

  const service = findServiceBySlug(slug, lang);
  if (service) {
    return NextResponse.json({
      success: true,
      data: {
        slug,
        kind: "service",
        serviceId: service.id,
        title: service.name,
        seoDescription: service.description,
        thumbnailUrl: service.imageUrl,
        content: getServiceDetailHtml(slug, lang),
      },
    });
  }

  return NextResponse.json(
    { success: false, error: "Page not found" },
    { status: 404 }
  );
}
