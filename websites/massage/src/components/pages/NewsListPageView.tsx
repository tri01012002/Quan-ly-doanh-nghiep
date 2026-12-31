"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { BookingTriggerButton } from "@/components/booking/BookingTriggerButton";
import { Icon } from "@/components/ui/Icon";
import { POST_CATEGORIES, READING_TRACKS, getPostsByLang } from "@/data/posts";
import { useServices } from "@/lib/live-prices";
import { formatDateDisplay } from "@/lib/format";
import { buildPublicHref, phrase, viEn } from "@/lib/i18n";
import type { LangCode } from "@/types/spa";

const PAGE_SIZE = 6;

export function NewsListPageView({
  lang,
  initialQuery = "",
  initialCategory = "",
}: {
  lang: LangCode;
  initialQuery?: string;
  initialCategory?: string;
}) {
  const allPosts = useMemo(() => getPostsByLang(lang), [lang]);
  const topServices = useServices(lang).slice(0, 5);

  const [query, setQuery] = useState(initialQuery);
  const [category, setCategory] = useState(initialCategory);
  const [page, setPage] = useState(1);

  const filteredPosts = useMemo(() => {
    const q = query.trim().toLowerCase();
    return allPosts.filter((post) => {
      if (category && post.categorySlug !== category) return false;
      if (!q) return true;
      return (
        post.translation.title.toLowerCase().includes(q) ||
        post.translation.excerpt.toLowerCase().includes(q) ||
        (post.categorySlug || "").toLowerCase().includes(q) ||
        `${post.translation.slug} ${post.translation.slug.replace(/-/g, " ")}`.includes(q)
      );
    });
  }, [allPosts, query, category]);

  const featuredPost = allPosts[0];
  const recentPosts = allPosts.slice(1, 5);
  const totalPages = Math.max(1, Math.ceil(filteredPosts.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pagePosts = filteredPosts.slice(
    (safePage - 1) * PAGE_SIZE,
    safePage * PAGE_SIZE
  );

  const handleSearch = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setPage(1);
  };

  return (
    <div className="pd-page tc pd-news-page">
      {/* Hero + Search */}
      <section className="tc-hero">
        <div className="wrap tc-hero-in tc-hero-full">
          <div className="tc-hero-txt">
            <nav aria-label={viEn(lang, "Tin tức", "News")} className="crumbs">
              <ol>
                <li>
                  <Link href={buildPublicHref(lang, "")}>
                    {viEn(lang, "Trang chủ", "Home")}
                  </Link>
                </li>
                <li aria-current="page">{viEn(lang, "Tin tức & Cẩm nang", "Wellness Journal")}</li>
              </ol>
            </nav>
            <p className="kicker kicker-l">DANAMA SPA · JOURNAL</p>
            <h1 className="public-page-h1-accent">
              {viEn(lang, "Cẩm Nang Massage & Chăm Sóc Sức Khỏe", "Da Nang Spa & Wellness Journal")}
            </h1>
            <p className="tc-lead">
              {viEn(
                lang,
                "Chia sẻ kinh nghiệm đi spa tại Đà Nẵng, lợi ích trị liệu cơ thể, phục hồi sau chuyến bay và bí quyết chăm sóc da.",
                "Practical Da Nang spa guides, body therapy insights, post-flight recovery tips, and skincare knowledge."
              )}
            </p>

            <form className="nb-search" onSubmit={handleSearch} role="search">
              <Icon name="globe" />
              <input
                type="search"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setPage(1);
                }}
                placeholder={viEn(
                  lang,
                  "Tìm bài viết (massage tre, da mặt, đường 2 Tháng 9...)",
                  "Search articles (bamboo massage, facial, 2 Thang 9...)"
                )}
              />
              <button type="submit" className="btn btn-orange">
                {viEn(lang, "Tìm kiếm", "Search")}
              </button>
            </form>
            <p className="nb-stat">
              {filteredPosts.length}{" "}
              {viEn(lang, "bài viết sẵn có", "articles available")}
              {category && (
                <>
                  {" "}
                  ·{" "}
                  <button
                    type="button"
                    onClick={() => {
                      setCategory("");
                      setPage(1);
                    }}
                    className="underline text-[color:var(--dn-clay-600)]"
                  >
                    {viEn(lang, "Xóa bộ lọc", "Clear filter")}
                  </button>
                </>
              )}
            </p>
          </div>
        </div>
      </section>

      <div className="flow">
        {/* Reading tracks */}
        <section className="sec">
          <div className="wrap">
            <div className="head rv-up">
              <p className="kicker">{viEn(lang, "Đọc theo nhu cầu của bạn", "Read by Need")}</p>
              <h2>{viEn(lang, "Chủ đề được du khách quan tâm nhất", "Most Popular Wellness Topics")}</h2>
            </div>

            <div className="nb-paths">
              {READING_TRACKS.map((track, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => {
                    setQuery(track.query);
                    setCategory("");
                    setPage(1);
                    document.getElementById("news-grid-anchor")?.scrollIntoView({ behavior: "smooth" });
                  }}
                  className="nb-path rv-up text-left"
                >
                  <span className="nb-path-ic" aria-hidden="true">
                    <Icon name={track.icon} />
                  </span>
                  <h3>{viEn(lang, track.titleVi, track.titleEn)}</h3>
                  <p>{viEn(lang, track.descVi, track.descEn)}</p>
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Featured + Recent */}
        {featuredPost && !query && !category && (
          <section className="sec sec-alt">
            <div className="wrap nb-top">
              <article className="nb-feat rv-up">
                <Link
                  className="nb-feat-img"
                  href={buildPublicHref(lang, `tin-tuc/${featuredPost.translation.slug}`)}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={featuredPost.translation.thumbnailUrl}
                    alt={featuredPost.translation.title}
                    className="h-full w-full object-cover"
                  />
                  <span className="nb-tag">
                    {viEn(lang, "Bài nổi bật", "Featured")}
                  </span>
                </Link>
                <div className="nb-feat-b">
                  <p className="nb-meta">
                    <time dateTime={featuredPost.publishedAt}>
                      {formatDateDisplay(featuredPost.publishedAt, lang)}
                    </time>
                  </p>
                  <h2>
                    <Link href={buildPublicHref(lang, `tin-tuc/${featuredPost.translation.slug}`)}>
                      {featuredPost.translation.title}
                    </Link>
                  </h2>
                  <p>{featuredPost.translation.excerpt}</p>
                  <Link
                    className="btn btn-line"
                    href={buildPublicHref(lang, `tin-tuc/${featuredPost.translation.slug}`)}
                  >
                    {viEn(lang, "Đọc bài viết", "Read Article")}
                    <Icon name="arrowRight" />
                  </Link>
                </div>
              </article>

              <aside className="nb-latest rv-up" aria-labelledby="news-latest-heading">
                <h2 className="nb-side-h" id="news-latest-heading">
                  {viEn(lang, "Mới cập nhật", "Latest Guides")}
                </h2>
                <ol>
                  {recentPosts.map((post) => (
                    <li key={post.id}>
                      <Link href={buildPublicHref(lang, `tin-tuc/${post.translation.slug}`)}>
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={post.translation.thumbnailUrl}
                          alt=""
                          loading="lazy"
                          className="h-16 w-24 rounded-lg object-cover"
                        />
                        <span>
                          <strong>{post.translation.title}</strong>
                          <small>{formatDateDisplay(post.publishedAt, lang)}</small>
                        </span>
                      </Link>
                    </li>
                  ))}
                </ol>
              </aside>
            </div>
          </section>
        )}

        {/* Main Articles Grid + Sidebar */}
        <section id="news-grid-anchor" className="sec">
          <div className="wrap">
            <div className="chips-f" role="group" aria-label={viEn(lang, "Danh mục bài viết", "Categories")}>
              <button
                type="button"
                aria-pressed={category === ""}
                onClick={() => {
                  setCategory("");
                  setPage(1);
                }}
              >
                {viEn(lang, "Tất cả", "All")}
              </button>
              {POST_CATEGORIES.map((cat) => (
                <button
                  key={cat.id}
                  type="button"
                  aria-pressed={category === cat.slug}
                  onClick={() => {
                    setCategory(cat.slug);
                    setPage(1);
                  }}
                >
                  {phrase(lang, cat.name)}
                </button>
              ))}
            </div>

            <div className="nb-layout">
              <div className="nb-main">
                {pagePosts.length === 0 ? (
                  <div className="nb-empty rounded-2xl border border-dashed border-[var(--dn-stone)] p-10 text-center text-[color:var(--dn-umber)]">
                    <p>{viEn(lang, "Không tìm thấy bài viết phù hợp.", "No matching articles found.")}</p>
                    <button
                      type="button"
                      onClick={() => {
                        setQuery("");
                        setCategory("");
                        setPage(1);
                      }}
                      className="btn btn-line btn-sm mt-4"
                    >
                      {viEn(lang, "Xem tất cả bài viết", "Reset filters")}
                    </button>
                  </div>
                ) : (
                  <div className="nb-grid">
                    {pagePosts.map((post) => (
                      <article key={post.id} className="nb-card">
                        <Link
                          href={buildPublicHref(lang, `tin-tuc/${post.translation.slug}`)}
                          className="nb-img block aspect-[16/10] overflow-hidden bg-[var(--dn-linen)]"
                        >
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img
                            src={post.translation.thumbnailUrl}
                            alt={post.translation.title}
                            loading="lazy"
                            className="h-full w-full object-cover"
                          />
                        </Link>
                        <div className="nb-b">
                          <p className="nb-meta">
                            <time dateTime={post.publishedAt}>
                              {formatDateDisplay(post.publishedAt, lang)}
                            </time>
                          </p>
                          <h3>
                            <Link href={buildPublicHref(lang, `tin-tuc/${post.translation.slug}`)}>
                              {post.translation.title}
                            </Link>
                          </h3>
                          <p className="nb-desc">{post.translation.excerpt}</p>
                          <Link
                            href={buildPublicHref(lang, `tin-tuc/${post.translation.slug}`)}
                            className="nb-more"
                          >
                            {viEn(lang, "Đọc tiếp", "Read more")} →
                          </Link>
                        </div>
                      </article>
                    ))}
                  </div>
                )}

                {totalPages > 1 && (
                  <nav className="tc-pager mt-8 flex items-center justify-center gap-2" aria-label="Pagination">
                    {Array.from({ length: totalPages }, (_, idx) => idx + 1).map((p) => (
                      <button
                        key={p}
                        type="button"
                        onClick={() => setPage(p)}
                        aria-current={safePage === p ? "page" : undefined}
                        className={`h-10 w-10 rounded-full border text-sm font-semibold ${
                          safePage === p
                            ? "border-[var(--dn-cocoa-950)] bg-[var(--dn-cocoa-950)] text-white"
                            : "border-[var(--dn-stone)] bg-[var(--dn-paper)] text-[color:var(--dn-cocoa-950)] hover:border-[var(--dn-clay-600)]"
                        }`}
                      >
                        {p}
                      </button>
                    ))}
                  </nav>
                )}
              </div>

              <aside className="nb-side space-y-6">
                <section className="nb-book rounded-2xl bg-[var(--dn-cocoa-950)] p-6 text-[color:var(--dn-ivory)]">
                  <p className="nb-side-k text-xs uppercase tracking-[0.18em] text-[color:var(--dn-clay-200)]">
                    DANAMA MASSAGE &amp; WELLNESS
                  </p>
                  <h3 className="mt-2 font-serif text-2xl font-semibold !text-[color:var(--dn-paper)]">
                    {viEn(lang, "Đặt lịch giữ phòng riêng", "Reserve Your Private Suite")}
                  </h3>
                  <p className="mt-2 text-sm text-[color:var(--dn-ivory)]/85">
                    {viEn(
                      lang,
                      "274 Đường 2 Tháng 9, Đà Nẵng · Mở cửa 7:30 – 19:30 hằng ngày.",
                      "274 2 Thang 9 Street, Da Nang · Open daily 7:30 AM – 7:30 PM."
                    )}
                  </p>
                  <div className="mt-4 flex flex-col gap-2">
                    <BookingTriggerButton className="btn btn-orange btn-block btn-sm">
                      <Icon name="calendar" />
                      <span>{viEn(lang, "Đặt lịch ngay", "Book Now")}</span>
                    </BookingTriggerButton>
                    <a href="tel:0935668313" className="btn btn-ghost btn-block btn-sm">
                      <Icon name="phone" />
                      <span>0935 668 313</span>
                    </a>
                  </div>
                </section>

                <section className="nb-box rounded-2xl border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-5">
                  <h3 className="nb-side-h text-lg font-semibold text-[color:var(--dn-cocoa-950)]">
                    {viEn(lang, "Liệu trình nổi bật", "Popular Treatments")}
                  </h3>
                  <ul className="mt-3 divide-y divide-[var(--dn-stone)]">
                    {topServices.map((svc) => (
                      <li key={svc.id} className="py-2.5">
                        <Link
                          href={svc.detailLink}
                          className="flex items-center justify-between gap-2 text-sm font-medium text-[color:var(--dn-cocoa-950)] transition hover:text-[color:var(--dn-clay-600)]"
                        >
                          <span className="truncate">{svc.name}</span>
                          <span className="shrink-0 text-xs text-[color:var(--dn-clay-600)]">→</span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                </section>
              </aside>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
