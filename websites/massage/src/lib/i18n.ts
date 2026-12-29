import i18nResources from "@/data/generated/i18n-resources.json";
import phrasebookRaw from "@/data/generated/phrasebook.json";
import type { LangCode } from "@/types/spa";

export const SUPPORTED_LANGS: readonly LangCode[] = ["vi", "en", "ko", "zh", "ja", "ru"] as const;
export const DEFAULT_LANG: LangCode = "vi";

export const LANG_LABELS: Record<LangCode, string> = {
  vi: "Tiếng Việt",
  en: "English",
  ko: "한국어",
  zh: "中文",
  ja: "日本語",
  ru: "Русский",
};

export const LANG_LOCALE_TAG: Record<LangCode, string> = {
  vi: "vi-VN",
  en: "en-US",
  ko: "ko-KR",
  zh: "zh-TW",
  ja: "ja-JP",
  ru: "ru-RU",
};

export const LANG_FLAG_CLASS: Record<LangCode, string> = {
  vi: "fi-vn",
  en: "fi-us",
  ko: "fi-kr",
  zh: "fi-cn",
  ja: "fi-jp",
  ru: "fi-ru",
};

export function normalizeLang(input?: string | null): LangCode | null {
  if (!input) return null;
  const raw = input.trim().toLowerCase().split("-")[0];
  if (raw === "vn" || raw === "vi") return "vi";
  if (raw === "en") return "en";
  if (raw === "kr" || raw === "ko") return "ko";
  if (raw === "zh" || raw === "cn") return "zh";
  if (raw === "ja" || raw === "jp") return "ja";
  if (raw === "ru") return "ru";
  return null;
}

export function resolveLang(input?: string | null): LangCode {
  return normalizeLang(input) ?? DEFAULT_LANG;
}

/**
 * Matches danamaspa.vn canonical URL structure:
 * - en -> "/en" prefix; legacy unprefixed content URLs remain supported.
 * - ko -> "/kr" prefix ("/kr", "/kr/dich-vu")
 * - vi/zh/ja/ru -> "/vi", "/zh", "/ja", "/ru"
 */
export function getLangPrefix(lang: LangCode): string {
  if (lang === "en") return "/en";
  if (lang === "ko") return "/kr";
  return `/${lang}`;
}

export function buildPublicHref(lang: LangCode, path: string = ""): string {
  const clean = path.trim().replace(/^\/+/, "").replace(/\/+$/, "");
  const prefix = getLangPrefix(lang);
  if (!clean) {
    return prefix || "/";
  }
  return `${prefix}/${clean}`;
}

export function stripLangPrefix(pathname: string): { lang: LangCode; rest: string } {
  const segments = pathname.split("/").filter(Boolean);
  const first = segments[0]?.toLowerCase() ?? "";
  const matched = normalizeLang(first);
  if (matched) {
    return { lang: matched, rest: segments.slice(1).join("/") };
  }
  return { lang: segments.length ? "en" : DEFAULT_LANG, rest: segments.join("/") };
}

type NestedDict = Record<string, unknown>;
const resources = i18nResources as Record<LangCode, { translation: NestedDict }>;
const phrasebook = phrasebookRaw as Record<string, Partial<Record<LangCode, string>>>;

function lookupPath(obj: NestedDict | undefined, path: string): string | undefined {
  if (!obj) return undefined;
  const parts = path.split(".");
  let cur: unknown = obj;
  for (const part of parts) {
    if (cur && typeof cur === "object" && part in (cur as NestedDict)) {
      cur = (cur as NestedDict)[part];
    } else {
      return undefined;
    }
  }
  return typeof cur === "string" ? cur : undefined;
}

/**
 * Lookup i18n key across all 6 languages recovered via REA (chunk 8896).
 */
export function t(lang: LangCode, key: string, vars?: Record<string, string | number>): string {
  const resolved =
    lookupPath(resources[lang]?.translation, key) ??
    lookupPath(resources.en?.translation, key) ??
    lookupPath(resources.vi?.translation, key) ??
    key;

  if (!vars) return resolved;
  return resolved.replace(/\{\{\s*(\w+)\s*\}\}/g, (_, k: string) =>
    vars[k] !== undefined ? String(vars[k]) : `{{${k}}}`
  );
}

/**
 * Phrasebook lookup recovered from REA chunk 4431 (supports `{n}` numeric templates).
 */
export function phrase(lang: LangCode, enText: string, viText?: string): string {
  const nums = Array.from(enText.matchAll(/\d+/g)).map((m) => m[0]);
  const templateKey = phrasebook[enText] ? enText : enText.replace(/\d+/g, "{n}");
  const localized = phrasebook[templateKey]?.[lang];
  if (localized) {
    let i = 0;
    return localized.replace(/\{n\}/g, () => nums[i++] ?? "");
  }
  return lang === "vi" ? viText ?? enText : enText;
}

export function viEn(lang: LangCode, viText: string, enText: string): string {
  return phrase(lang, enText, viText);
}
