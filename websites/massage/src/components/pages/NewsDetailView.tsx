"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { BookingTriggerButton } from "@/components/booking/BookingTriggerButton";
import { Icon } from "@/components/ui/Icon";
import { publicApi } from "@/lib/api-client";
import { formatDateDisplay } from "@/lib/format";
import { buildPublicHref, viEn } from "@/lib/i18n";
import type { LangCode, PostItem } from "@/types/spa";

export function NewsDetailView({
  lang,
  post,
  relatedPosts,
}: {
  lang: LangCode;
  post: PostItem;
  relatedPosts: PostItem[];
}) {
  const [likes, setLikes] = useState<number>(0);
  const [liked, setLiked] = useState<boolean>(false);
  const [toggling, setToggling] = useState<boolean>(false);

  const slug = post.translation.slug;

  useEffect(() => {
    let cancelled = false;
    publicApi
      .getPostEngagement(slug)
      .then((res) => {
        if (!cancelled && res.success) {
          setLikes(res.data.likes);
          setLiked(res.data.liked);
        }
      })
      .catch(() => {
        // Use initial fallback count when offline
      });
    return () => {
      cancelled = true;
    };
  }, [slug]);

  const handleToggleLike = async () => {
    if (toggling) return;
    const next = !liked;
    const before = { likes, liked };
    setLiked(next);
    setLikes((c) => Math.max(0, c + (next ? 1 : -1)));
    setToggling(true);
    try {
      const res = await publicApi.togglePostLike(slug, next);
      if (res.success) {
        setLikes(res.data.likes);
        setLiked(res.data.liked);
      }
    } catch {
      setLikes(before.likes);
      setLiked(before.liked);
    } finally {
      setToggling(false);
    }
  };

  return (
    <div className="pd-page tc">
      <header className="tc-hero tc-hero-s">
        <div className="wrap">
          <nav aria-label={viEn(lang, "Tin tức", "News")} className="crumbs">
            <ol>
              <li>
                <Link href={buildPublicHref(lang, "")}>
                  {viEn(lang, "Trang chủ", "Home")}
                </Link>
              </li>
              <li>
                <Link href={buildPublicHref(lang, "tin-tuc")}>
                  {viEn(lang, "Tin tức", "News")}
                </Link>
              </li>
              <li aria-current="page">{post.translation.title}</li>
            </ol>
          </nav>

          <p className="kicker kicker-l">
            {post.categorySlug?.replace(/-/g, " ") || "DANAMA SPA JOURNAL"}
          </p>
          <h1 className="max-w-4xl">{post.translation.title}</h1>
          <div className="mt-3 flex flex-wrap items-center gap-4 text-sm text-[color:var(--dn-umber)]">
            <time dateTime={post.publishedAt}>
              {formatDateDisplay(post.publishedAt, lang)}
            </time>
            <span>·</span>
            <span>Danama Spa Đà Nẵng</span>
            <button
              type="button"
              onClick={handleToggleLike}
              disabled={toggling}
              aria-pressed={liked}
              className={`ml-auto inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                liked
                  ? "border-[var(--dn-cocoa-950)] bg-[var(--dn-cocoa-950)] text-[color:var(--dn-ivory)]"
                  : "border-[var(--dn-stone)] bg-[var(--dn-paper)] text-[color:var(--dn-cocoa-950)] hover:border-[var(--dn-clay-600)]"
              }`}
            >
              <Icon name="star" className="h-4 w-4" />
              <span>
                {liked
                  ? viEn(lang, "Đã thích", "Liked")
                  : viEn(lang, "Hữu ích", "Helpful")}{" "}
                ({likes})
              </span>
            </button>
          </div>
        </div>
      </header>

      <div className="flow">
        <section className="sec">
          <div className="wrap max-w-4xl">
            <article className="rounded-3xl border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-6 sm:p-10 shadow-sm">
              <div
                className="pd-prose"
                dangerouslySetInnerHTML={{
                  __html: post.translation.content || `<p>${post.translation.excerpt}</p>`,
                }}
              />

              <div className="mt-10 flex flex-wrap items-center justify-between gap-4 border-t border-[var(--dn-stone)] pt-6">
                <div>
                  <p className="font-serif text-xl font-semibold text-[color:var(--dn-cocoa-950)]">
                    {viEn(lang, "Trải nghiệm ngay tại Danama Spa Đà Nẵng", "Experience It at Danama Spa Da Nang")}
                  </p>
                  <p className="text-sm text-[color:var(--dn-umber)]">
                    {viEn(
                      lang,
                      "274 Đường 2 Tháng 9, Đà Nẵng · Giá đã gồm tip · Mở cửa 7:30 – 19:30",
                      "274 2 Thang 9 Street, Da Nang · Tips included · Open 7:30 AM – 7:30 PM"
                    )}
                  </p>
                </div>
                <BookingTriggerButton className="btn btn-orange">
                  <Icon name="calendar" />
                  <span>{viEn(lang, "Đặt lịch ngay", "Book Now")}</span>
                </BookingTriggerButton>
              </div>
            </article>
          </div>
        </section>

        {relatedPosts.length > 0 && (
          <section className="sec sec-alt">
            <div className="wrap">
              <div className="head">
                <p className="kicker">{viEn(lang, "Đọc thêm", "More Guides")}</p>
                <h2>{viEn(lang, "Bài viết liên quan", "Related Articles")}</h2>
              </div>
              <div className="nb-grid">
                {relatedPosts.map((item) => (
                  <article key={item.id} className="nb-card">
                    <Link
                      href={buildPublicHref(lang, `tin-tuc/${item.translation.slug}`)}
                      className="nb-img block aspect-[16/10] overflow-hidden bg-[var(--dn-linen)]"
                    >
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={item.translation.thumbnailUrl}
                        alt={item.translation.title}
                        loading="lazy"
                        className="h-full w-full object-cover"
                      />
                    </Link>
                    <div className="nb-b">
                      <p className="nb-meta">
                        <time dateTime={item.publishedAt}>
                          {formatDateDisplay(item.publishedAt, lang)}
                        </time>
                      </p>
                      <h3>
                        <Link href={buildPublicHref(lang, `tin-tuc/${item.translation.slug}`)}>
                          {item.translation.title}
                        </Link>
                      </h3>
                      <p className="nb-desc">{item.translation.excerpt}</p>
                    </div>
                  </article>
                ))}
              </div>
            </div>
          </section>
        )}
      </div>
    </div>
  );
}
