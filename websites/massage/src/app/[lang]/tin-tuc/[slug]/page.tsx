import type { Metadata } from "next";
import React from "react";
import { notFound } from "next/navigation";
import { NewsDetailView } from "@/components/pages/NewsDetailView";
import { findPostBySlug, getPostsByLang } from "@/data/posts";
import { resolveLang } from "@/lib/i18n";

export function generateStaticParams({ params }: { params: { lang: string } }) {
  return getPostsByLang(resolveLang(params.lang)).map(({ translation }) => ({
    slug: translation.slug,
  }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ lang: string; slug: string }>;
}): Promise<Metadata> {
  const { lang: rawLang, slug } = await params;
  const lang = resolveLang(rawLang);
  const post = findPostBySlug(slug, lang);
  if (!post) return { title: "Article Not Found" };
  return {
    title: post.translation.seoTitle || post.translation.title,
    description: post.translation.seoDescription || post.translation.excerpt,
    openGraph: {
      title: post.translation.title,
      description: post.translation.excerpt,
      images: post.translation.thumbnailUrl ? [post.translation.thumbnailUrl] : undefined,
    },
  };
}

export default async function NewsDetailPage({
  params,
}: {
  params: Promise<{ lang: string; slug: string }>;
}) {
  const { lang: rawLang, slug } = await params;
  const lang = resolveLang(rawLang);
  const post = findPostBySlug(slug, lang);
  if (!post) {
    notFound();
  }
  const relatedPosts = getPostsByLang(lang)
    .filter((p) => p.id !== post.id)
    .slice(0, 3);

  return <NewsDetailView lang={lang} post={post} relatedPosts={relatedPosts} />;
}
