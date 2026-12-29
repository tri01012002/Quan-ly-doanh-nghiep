"use client";

import React, { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { publicApi } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { buildPublicHref, t } from "@/lib/i18n";
import type { LangCode, PostItem, ServiceItem } from "@/types/spa";

const ACCENTS = [
  "from-[var(--dn-cocoa-800)] via-[var(--dn-cocoa-900)] to-[var(--dn-cocoa-950)]",
  "from-[var(--dn-clay-500)] via-[var(--dn-clay-600)] to-[var(--dn-clay-700)]",
  "from-[var(--dn-cocoa-500)] via-[var(--dn-cocoa-600)] to-[var(--dn-cocoa-950)]",
  "from-[var(--dn-sand)] via-[var(--dn-clay-500)] to-[var(--dn-cocoa-900)]",
];

interface SearchResultCard {
  key: string;
  href: string;
  title: string;
  description: string;
  imageUrl: string | null;
  accentClass: string;
  badge: string;
}

interface SearchDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  lang: LangCode;
}

export function SearchDialog({ open, onOpenChange, lang }: SearchDialogProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [loadingDefaults, setLoadingDefaults] = useState(false);
  const [matchedPosts, setMatchedPosts] = useState<PostItem[]>([]);
  const [matchedServices, setMatchedServices] = useState<ServiceItem[]>([]);
  const [defaultPosts, setDefaultPosts] = useState<PostItem[]>([]);
  const [defaultServices, setDefaultServices] = useState<ServiceItem[]>([]);
  const [keywords, setKeywords] = useState<string[]>([]);

  const trimmed = query.trim();
  const deferredQuery = useDeferredValue(trimmed);

  useEffect(() => {
    if (!open) {
      setQuery("");
      setSearching(false);
      setMatchedPosts([]);
      setMatchedServices([]);
      setKeywords([]);
      return;
    }
    const timer = window.setTimeout(() => inputRef.current?.focus(), 40);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onOpenChange(false);
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("keydown", onKey);
    };
  }, [open, onOpenChange]);

  useEffect(() => {
    if (!open) return;
    let alive = true;
    const ctrl = new AbortController();
    setLoadingDefaults(true);
    Promise.all([
      publicApi.getPosts(lang, { page: 1, limit: 3 }),
      publicApi.getServices(lang, undefined, ctrl.signal),
    ])
      .then(([postsRes, svcRes]) => {
        if (!alive) return;
        setDefaultPosts(postsRes.data.items ?? []);
        setDefaultServices((svcRes.data ?? []).slice(0, 4));
      })
      .catch(() => {
        if (!alive) return;
        setDefaultPosts([]);
        setDefaultServices([]);
      })
      .finally(() => {
        if (alive) setLoadingDefaults(false);
      });
    return () => {
      alive = false;
      ctrl.abort();
    };
  }, [open, lang]);

  useEffect(() => {
    if (!open) return;
    if (deferredQuery.length < 2) {
      setMatchedPosts([]);
      setMatchedServices([]);
      setKeywords([]);
      setSearching(false);
      return;
    }
    let alive = true;
    const ctrl = new AbortController();
    const timer = window.setTimeout(async () => {
      setSearching(true);
      try {
        const [postsRes, svcRes, suggestRes] = await Promise.all([
          publicApi.getPosts(lang, { page: 1, limit: 5, q: deferredQuery }),
          publicApi.getServices(lang, deferredQuery, ctrl.signal),
          publicApi.getSearchSuggest(lang, deferredQuery, 8, ctrl.signal),
        ]);
        if (!alive) return;
        setMatchedPosts(postsRes.data.items ?? []);
        setMatchedServices(svcRes.data ?? []);
        setKeywords((suggestRes.data.keywords ?? []).map((k) => k.term).slice(0, 6));
      } catch {
        if (!alive) return;
        setMatchedPosts([]);
        setMatchedServices([]);
        setKeywords([]);
      } finally {
        if (alive) setSearching(false);
      }
    }, 200);
    return () => {
      alive = false;
      ctrl.abort();
      window.clearTimeout(timer);
    };
  }, [open, deferredQuery, lang]);

  const mapPost = (post: PostItem, idx: number): SearchResultCard => ({
    key: `post-${post.id}`,
    href: buildPublicHref(lang, `tin-tuc/${post.translation.slug}`),
    title: post.translation.title,
    description: post.translation.excerpt || t(lang, "nav.search.articleFallback"),
    imageUrl: post.translation.thumbnailUrl || null,
    accentClass: ACCENTS[idx % ACCENTS.length],
    badge: t(lang, "nav.search.posts"),
  });

  const mapService = (svc: ServiceItem, idx: number): SearchResultCard => ({
    key: `service-${svc.id}`,
    href: svc.detailLink,
    title: svc.name,
    description: svc.description || t(lang, "form.serviceDescriptionFallback"),
    imageUrl: svc.imageUrl || null,
    accentClass: ACCENTS[idx % ACCENTS.length],
    badge: t(lang, "nav.search.services"),
  });

  const suggestions = useMemo(
    () => [
      ...defaultServices.slice(0, 2).map((s, i) => mapService(s, i)),
      ...defaultPosts.slice(0, 2).map((p, i) => mapPost(p, i + 2)),
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [defaultServices, defaultPosts, lang]
  );

  const postResults = useMemo(
    () => matchedPosts.map((p, i) => mapPost(p, i)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [matchedPosts, lang]
  );

  const serviceResults = useMemo(
    () => matchedServices.slice(0, 5).map((s, i) => mapService(s, i + 1)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [matchedServices, lang]
  );

  const popularTerms = useMemo(
    () =>
      Array.from(
        new Set([
          ...defaultServices.map((s) => s.name),
          ...defaultPosts.map((p) => p.translation.title),
        ])
      ).slice(0, 5),
    [defaultServices, defaultPosts]
  );

  if (!open) return null;

  const isIdle = deferredQuery.length < 2;
  const isEmpty =
    !isIdle && !searching && postResults.length === 0 && serviceResults.length === 0;

  return (
    <div
      className="fixed inset-0 z-[160] flex items-center justify-center bg-black/65 p-3 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={t(lang, "nav.search.title")}
      onClick={(e) => {
        if (e.target === e.currentTarget) onOpenChange(false);
      }}
    >
      <div className="relative w-[min(96vw,980px)] overflow-hidden rounded-[30px] border border-[var(--dn-clay-200)]/20 bg-[linear-gradient(180deg,rgba(27,61,46,0.98),rgba(19,45,34,0.97))] text-[color:var(--dn-ivory)] shadow-[0_36px_120px_rgba(27,61,46,0.62)]">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_top_left,rgba(215,194,192,0.16),transparent_36%),radial-gradient(circle_at_bottom_right,rgba(151,107,104,0.14),transparent_30%)]" />

        <button
          type="button"
          onClick={() => onOpenChange(false)}
          className="absolute right-4 top-4 z-10 flex h-11 w-11 cursor-pointer items-center justify-center rounded-full border border-[var(--dn-clay-200)]/25 bg-[var(--dn-cocoa-900)]/60 text-[color:var(--dn-clay-200)] transition hover:border-[var(--dn-clay-200)] hover:text-white"
          aria-label="Close search"
        >
          <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M18 6 6 18M6 6l12 12" />
          </svg>
        </button>

        <div className="relative px-4 pb-4 pt-14 sm:px-6 sm:pb-6 sm:pt-16 md:px-9 md:pb-8">
          <div className="rounded-[28px] border border-[var(--dn-clay-200)]/18 bg-[linear-gradient(180deg,rgba(21,49,37,0.98),rgba(27,61,46,0.94))] shadow-[0_22px_60px_rgba(0,0,0,0.28)]">
            <div className="px-4 pb-4 pt-5 sm:px-6 sm:pb-5 sm:pt-6 md:px-9 md:pb-7 md:pt-8">
              <div className="flex items-center gap-3 text-[color:var(--dn-clay-200)]">
                <svg
                  viewBox="0 0 24 24"
                  className="h-6 w-6 shrink-0 md:h-7 md:w-7"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <circle cx="11" cy="11" r="7" />
                  <path d="M21 21l-3.5-3.5" />
                </svg>
                <input
                  ref={inputRef}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder={t(lang, "nav.search.placeholder")}
                  autoComplete="off"
                  spellCheck={false}
                  className="h-14 w-full border-0 bg-transparent text-[1.2rem] text-white placeholder:text-white/30 focus:outline-none sm:h-16 sm:text-[1.6rem] md:text-[2rem]"
                  aria-label={t(lang, "nav.search.title")}
                />
              </div>
              <div className="mt-1 h-px w-full bg-[linear-gradient(90deg,rgba(151,77,64,0.75),rgba(151,77,64,0.15))]" />

              <div className="mt-4 flex flex-col gap-2 text-[11px] uppercase tracking-[0.22em] text-white/40 sm:flex-row sm:items-center sm:justify-between">
                <p>{searching ? t(lang, "nav.search.loading") : t(lang, "nav.search.minChars")}</p>
                <p className="flex items-center gap-2">
                  <span>{t(lang, "nav.search.escapeHint")}</span>
                  <kbd className="rounded-md border border-white/10 bg-white/[0.04] px-2 py-1 text-[10px] tracking-[0.2em] text-white/60">
                    ESC
                  </kbd>
                </p>
              </div>

              <div className="mt-7 max-h-[min(46vh,440px)] space-y-6 overflow-y-auto pr-1">
                {isIdle ? (
                  <section className="space-y-4">
                    <div>
                      <p className="text-xs uppercase tracking-[0.24em] text-white/35">
                        {t(lang, "nav.search.description")}
                      </p>
                      <h3 className="mt-2 text-[1.35rem] font-semibold text-[var(--accent-strong)]">
                        {t(lang, "nav.search.suggestions")}
                      </h3>
                    </div>
                    {loadingDefaults ? (
                      <p className="text-sm text-white/45">{t(lang, "nav.search.loading")}</p>
                    ) : (
                      <div className="space-y-3">
                        {suggestions.map((item) => (
                          <ResultRow
                            key={item.key}
                            item={item}
                            onSelect={() => onOpenChange(false)}
                          />
                        ))}
                      </div>
                    )}
                  </section>
                ) : (
                  <section className="space-y-6">
                    {keywords.length > 0 && (
                      <div className="space-y-3">
                        <h3 className="text-xs uppercase tracking-[0.24em] text-white/40">
                          {t(lang, "nav.search.popular")}
                        </h3>
                        <div className="flex flex-wrap gap-2">
                          {keywords.map((term) => (
                            <button
                              key={term}
                              type="button"
                              onClick={() => setQuery(term)}
                              className="cursor-pointer rounded-full border border-white/10 bg-white/[0.04] px-4 py-2 text-sm text-white/75 transition hover:border-[rgba(151,77,64,0.4)] hover:text-white"
                            >
                              #{term}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {serviceResults.length > 0 && (
                      <div className="space-y-3">
                        <h3 className="text-xs uppercase tracking-[0.24em] text-white/40">
                          {t(lang, "nav.search.services")}
                        </h3>
                        <div className="space-y-3">
                          {serviceResults.map((item) => (
                            <ResultRow
                              key={item.key}
                              item={item}
                              onSelect={() => onOpenChange(false)}
                            />
                          ))}
                        </div>
                      </div>
                    )}

                    {postResults.length > 0 && (
                      <div className="space-y-3">
                        <h3 className="text-xs uppercase tracking-[0.24em] text-white/40">
                          {t(lang, "nav.search.posts")}
                        </h3>
                        <div className="space-y-3">
                          {postResults.map((item) => (
                            <ResultRow
                              key={item.key}
                              item={item}
                              onSelect={() => onOpenChange(false)}
                            />
                          ))}
                        </div>
                      </div>
                    )}

                    {isEmpty && (
                      <div className="rounded-[22px] border border-dashed border-white/10 bg-white/[0.02] px-4 py-6 text-sm text-white/50">
                        {t(lang, "nav.search.empty")}
                      </div>
                    )}
                  </section>
                )}

                {popularTerms.length > 0 && (
                  <section className="space-y-3 pt-1">
                    <h3 className="text-xs uppercase tracking-[0.24em] text-white/40">
                      {t(lang, "nav.search.popular")}
                    </h3>
                    <div className="flex flex-wrap gap-2">
                      {popularTerms.map((term) => (
                        <button
                          key={term}
                          type="button"
                          onClick={() => setQuery(term)}
                          className="max-w-full cursor-pointer rounded-full border border-white/10 bg-white/[0.04] px-4 py-2 text-sm text-white/75 transition hover:border-[rgba(151,77,64,0.4)] hover:text-white"
                        >
                          <span className="block max-w-[220px] truncate">#{term}</span>
                        </button>
                      ))}
                    </div>
                  </section>
                )}
              </div>
            </div>

            <div className="flex flex-col gap-2 border-t border-white/10 bg-white/[0.02] px-6 py-3 text-[10px] uppercase tracking-[0.18em] text-white/35 sm:flex-row sm:items-center sm:justify-between md:px-9">
              <div className="flex items-center gap-4">
                <span className="flex items-center gap-2">
                  <span className="inline-flex h-2 w-2 rounded-full bg-[#25d366]" />
                  {t(lang, "nav.search.footerStatus")}
                </span>
                <span>{t(lang, "nav.search.footerRegion")}</span>
              </div>
              <span>{t(lang, "nav.search.footerCaption")}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function ResultRow({
  item,
  onSelect,
}: {
  item: SearchResultCard;
  onSelect: () => void;
}) {
  return (
    <Link
      href={item.href}
      onClick={onSelect}
      className="group flex items-center gap-3 rounded-[22px] border border-white/10 bg-white/[0.03] px-3 py-3 transition duration-300 hover:border-[rgba(151,77,64,0.4)] hover:bg-white/[0.06] sm:gap-4 sm:px-4"
    >
      {item.imageUrl ? (
        <div className="h-16 w-16 shrink-0 overflow-hidden rounded-[18px] border border-white/10 bg-black/20 sm:h-[70px] sm:w-[70px]">
          <img
            src={item.imageUrl}
            alt={item.title}
            className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
            loading="lazy"
          />
        </div>
      ) : (
        <div
          className={cn(
            "grid h-16 w-16 shrink-0 place-items-center rounded-[18px] border border-white/10 bg-gradient-to-br text-sm font-semibold text-white sm:h-[70px] sm:w-[70px]",
            item.accentClass
          )}
        >
          {item.title.slice(0, 2).toUpperCase()}
        </div>
      )}
      <div className="min-w-0 flex-1">
        <p className="text-[10px] uppercase tracking-[0.22em] text-white/40">{item.badge}</p>
        <h4 className="mt-1 truncate text-base font-semibold leading-tight text-white">
          {item.title}
        </h4>
        <p className="mt-1 line-clamp-2 text-sm leading-relaxed text-white/55">
          {item.description}
        </p>
      </div>
      <div className="hidden shrink-0 text-white/25 transition group-hover:translate-x-0.5 group-hover:text-[var(--accent-strong)] sm:block">
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8">
          <path d="M9 6l6 6-6 6" />
        </svg>
      </div>
    </Link>
  );
}
