import type { Metadata } from "next";
import React from "react";
import { notFound } from "next/navigation";
import { SlugPageView } from "@/components/pages/SlugPageView";
import { POLICY_PAGES, findPolicyPage, getServiceDetailHtml } from "@/data/cms-pages";
import { SERVICE_CATALOG, findServiceBySlug, getServicesByLang } from "@/data/services";
import { resolveLang } from "@/lib/i18n";

export function generateStaticParams() {
  return [...SERVICE_CATALOG, ...POLICY_PAGES].map(({ slug }) => ({ slug }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ lang: string; slug: string }>;
}): Promise<Metadata> {
  const { lang: rawLang, slug } = await params;
  const lang = resolveLang(rawLang);

  const policy = findPolicyPage(slug);
  if (policy) {
    const isVi = lang === "vi";
    return {
      title: isVi ? policy.title.vi : policy.title.en,
      description: isVi ? policy.seoDescription.vi : policy.seoDescription.en,
    };
  }

  const service = findServiceBySlug(slug, lang);
  if (service) {
    return {
      title: service.name,
      description: service.description || `${service.name} — Danama Spa Da Nang`,
      openGraph: {
        title: service.name,
        description: service.description,
        images: service.imageUrl ? [service.imageUrl] : undefined,
      },
    };
  }

  return { title: "Not Found" };
}

export default async function DynamicSlugPage({
  params,
}: {
  params: Promise<{ lang: string; slug: string }>;
}) {
  const { lang: rawLang, slug } = await params;
  const lang = resolveLang(rawLang);

  const policy = findPolicyPage(slug);
  if (policy) {
    return <SlugPageView mode="policy" lang={lang} policy={policy} />;
  }

  const service = findServiceBySlug(slug, lang);
  if (service) {
    const allServices = getServicesByLang(lang);
    const detailHtml = getServiceDetailHtml(slug, lang);
    return (
      <SlugPageView
        mode="service"
        lang={lang}
        service={service}
        allServices={allServices}
        detailHtml={detailHtml}
      />
    );
  }

  notFound();
}
