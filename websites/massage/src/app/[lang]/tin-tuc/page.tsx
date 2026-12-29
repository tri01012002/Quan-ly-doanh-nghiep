import type { Metadata } from "next";
import React from "react";
import { NewsListPageView } from "@/components/pages/NewsListPageView";
import { resolveLang, viEn } from "@/lib/i18n";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ lang: string }>;
}): Promise<Metadata> {
  const { lang: rawLang } = await params;
  const lang = resolveLang(rawLang);
  return {
    title: viEn(lang, "Tin Tức & Cẩm Nang Spa Đà Nẵng", "Da Nang Spa Journal & Guides"),
    description: viEn(
      lang,
      "Cẩm nang đi massage Đà Nẵng, lợi ích trị liệu cơ thể, phục hồi da cháy nắng và bí quyết chọn liệu trình phù hợp.",
      "Da Nang massage guides, therapy comparisons, post-beach skincare tips, and travel wellness articles."
    ),
  };
}

export default async function NewsListPage({
  params,
  searchParams,
}: {
  params: Promise<{ lang: string }>;
  searchParams: Promise<{ q?: string; category?: string }>;
}) {
  const [{ lang: rawLang }, sp] = await Promise.all([params, searchParams]);
  return (
    <NewsListPageView
      lang={resolveLang(rawLang)}
      initialQuery={typeof sp.q === "string" ? sp.q : ""}
      initialCategory={typeof sp.category === "string" ? sp.category : ""}
    />
  );
}
