import type { Metadata } from "next";
import React from "react";
import { ContactPageView } from "@/components/pages/ContactPageView";
import { resolveLang, viEn } from "@/lib/i18n";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ lang: string }>;
}): Promise<Metadata> {
  const { lang: rawLang } = await params;
  const lang = resolveLang(rawLang);
  return {
    title: viEn(lang, "Liên Hệ Danama Spa Đà Nẵng", "Contact Danama Spa Da Nang"),
    description: viEn(
      lang,
      "Bản đồ chỉ đường 274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng, hotline 0935668313.",
      "Maps & directions for 274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang, hotline 0935668313."
    ),
  };
}

export default async function ContactPage({
  params,
}: {
  params: Promise<{ lang: string }>;
}) {
  const { lang: rawLang } = await params;
  return <ContactPageView lang={resolveLang(rawLang)} />;
}
