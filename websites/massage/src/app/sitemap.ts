import type { MetadataRoute } from "next";
import { POLICY_PAGES } from "@/data/cms-pages";
import { getPostsByLang } from "@/data/posts";
import { SERVICE_CATALOG } from "@/data/services";
import { SITE_URL } from "@/data/site-config";
import { buildPublicHref, SUPPORTED_LANGS } from "@/lib/i18n";

const STATIC_PATHS = [
  "",
  "gioi-thieu",
  "dich-vu",
  "price-list",
  "tin-tuc",
  "contact",
];

export default function sitemap(): MetadataRoute.Sitemap {
  const entries: MetadataRoute.Sitemap = [];
  const now = new Date();

  for (const lang of SUPPORTED_LANGS) {
    for (const p of STATIC_PATHS) {
      entries.push({
        url: `${SITE_URL}${buildPublicHref(lang, p)}`,
        lastModified: now,
        changeFrequency: p === "" ? "daily" : "weekly",
        priority: p === "" ? 1.0 : 0.85,
      });
    }

    for (const svc of SERVICE_CATALOG) {
      entries.push({
        url: `${SITE_URL}${buildPublicHref(lang, svc.slug)}`,
        lastModified: now,
        changeFrequency: "weekly",
        priority: 0.8,
      });
    }

    for (const pol of POLICY_PAGES) {
      entries.push({
        url: `${SITE_URL}${buildPublicHref(lang, pol.slug)}`,
        lastModified: now,
        changeFrequency: "monthly",
        priority: 0.4,
      });
    }

    if (lang === "vi" || lang === "en") {
      for (const post of getPostsByLang(lang)) {
        entries.push({
          url: `${SITE_URL}${buildPublicHref(lang, `tin-tuc/${post.translation.slug}`)}`,
          lastModified: new Date(post.updatedAt),
          changeFrequency: "monthly",
          priority: 0.7,
        });
      }
    }
  }

  return entries;
}
