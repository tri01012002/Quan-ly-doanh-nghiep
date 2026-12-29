import type { Metadata } from "next";
import React from "react";
import { AboutPageView } from "@/components/pages/AboutPageView";
import { resolveLang, viEn } from "@/lib/i18n";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ lang: string }>;
}): Promise<Metadata> {
  const { lang: rawLang } = await params;
  const lang = resolveLang(rawLang);
  return {
    title: viEn(lang, "Giới Thiệu Danama Spa Đà Nẵng", "About Danama Spa Da Nang"),
    description: viEn(
      lang,
      "Câu chuyện thương hiệu Danama Spa Đà Nẵng tại 274 Đường 2 Tháng 9, Phường Hòa Cường — mỹ phẩm Dermalogica chính hãng, thảo dược Việt và giá đã gồm tip.",
      "Our story at Danama Spa Da Nang (274 2 Thang 9 Street, Hoa Cuong Ward) — authentic Dermalogica skincare, Vietnamese herbs, and tip-inclusive pricing."
    ),
  };
}

export default async function AboutPage({
  params,
}: {
  params: Promise<{ lang: string }>;
}) {
  const { lang: rawLang } = await params;
  return <AboutPageView lang={resolveLang(rawLang)} />;
}
