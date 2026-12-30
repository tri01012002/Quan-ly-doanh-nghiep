"use client";

import React, { useRef, useState } from "react";
import { BookingTriggerButton } from "@/components/booking/BookingTriggerButton";
import { Icon } from "@/components/ui/Icon";
import { viEn } from "@/lib/i18n";
import type { BranchInfo, LangCode } from "@/types/spa";

export function BranchCarousel({
  branches,
  lang,
}: {
  branches: BranchInfo[];
  lang: LangCode;
}) {
  const trackRef = useRef<HTMLDivElement>(null);
  const [activeIdx, setActiveIdx] = useState(0);

  const scrollToBranch = (idx: number) => {
    const track = trackRef.current;
    const card = track?.children.item(idx) as HTMLElement | null;
    if (!track || !card) return;
    const padL = Number.parseFloat(window.getComputedStyle(track).paddingLeft) || 0;
    const targetLeft =
      card.getBoundingClientRect().left -
      track.getBoundingClientRect().left +
      track.scrollLeft -
      track.clientLeft -
      padL;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    track.scrollTo({ left: targetLeft, behavior: reduced ? "auto" : "smooth" });
    setActiveIdx(idx);
  };

  const handleTrackScroll = (e: React.UIEvent<HTMLDivElement>) => {
    const track = e.currentTarget;
    const padL = Number.parseFloat(window.getComputedStyle(track).paddingLeft) || 0;
    const origin = track.getBoundingClientRect().left + track.clientLeft + padL;
    let closest = 0;
    let minDist = Infinity;
    Array.from(track.children).forEach((el, i) => {
      const dist = Math.abs(el.getBoundingClientRect().left - origin);
      if (dist < minDist) {
        minDist = dist;
        closest = i;
      }
    });
    setActiveIdx(closest);
  };

  return (
    <div className="branch-carousel">
      {branches.length > 1 && (
        <div
          className="branch-picker"
          role="group"
          aria-label={viEn(lang, "Chọn cơ sở", "Choose location")}
        >
          {branches.map((branch, idx) => (
            <button
              key={branch.id}
              type="button"
              className={`branch-tab${activeIdx === idx ? " is-active" : ""}`}
              aria-pressed={activeIdx === idx}
              onClick={() => scrollToBranch(idx)}
            >
              <span className="branch-tab-number">{branch.code}</span>
              <span className="branch-tab-name">
                <b>{branch.title}</b>
                <small>{branch.streetLabel}</small>
              </span>
              <span className="branch-tab-check" aria-hidden="true">
                ✓
              </span>
            </button>
          ))}
        </div>
      )}

      <div
        className="branch-carousel-track"
        ref={trackRef}
        onScroll={handleTrackScroll}
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.target !== e.currentTarget) return;
          if (e.key === "ArrowLeft") {
            e.preventDefault();
            scrollToBranch(Math.max(0, activeIdx - 1));
          } else if (e.key === "ArrowRight") {
            e.preventDefault();
            scrollToBranch(Math.min(branches.length - 1, activeIdx + 1));
          }
        }}
      >
        {branches.map((branch) => (
          <article key={branch.id} className="branch">
            <div className="branch-img">
              <img
                src={branch.image}
                alt={branch.title}
                width={960}
                height={600}
                loading="lazy"
                decoding="async"
              />
              <span className="branch-no">{branch.branchLabel}</span>
              {branch.ratingText && (
                <a
                  className="branch-rate"
                  href={branch.reviewUrl}
                  target="_blank"
                  rel="noopener noreferrer nofollow"
                  aria-label={`${branch.title} · ${branch.ratingText}/5 · Google Maps`}
                >
                  <b>G&nbsp;{branch.ratingText}</b>
                  <span className="stars" aria-hidden="true">
                    ★
                  </span>
                  <span>{branch.reviewCountText}</span>
                  <span aria-hidden="true">↗</span>
                </a>
              )}
            </div>

            <div className="branch-b">
              <h3>{branch.title}</h3>
              <ul className="branch-details">
                <li>
                  <Icon name="pin" />
                  <address>{branch.address}</address>
                </li>
                <li>
                  <Icon name="clock" />
                  <span>{branch.hours}</span>
                </li>
                <li>
                  <Icon name="phone" />
                  <a href={branch.telHref}>
                    {branch.hotline}
                    <span aria-hidden="true"> ↗</span>
                  </a>
                </li>
                {branch.note && (
                  <li className="branch-note">
                    <Icon name="people" />
                    <span>{branch.note}</span>
                  </li>
                )}
              </ul>
              <div className="branch-cta">
                <BookingTriggerButton className="btn">
                  <Icon name="calendar" />
                  {viEn(lang, "Đặt lịch", "Book a visit")}
                </BookingTriggerButton>
                <a
                  className="btn btn-line"
                  href={branch.mapUrl}
                  target="_blank"
                  rel="noopener noreferrer nofollow"
                >
                  <Icon name="pin" />
                  {viEn(lang, "Chỉ đường", "Get directions")}
                </a>
              </div>
            </div>
          </article>
        ))}
      </div>

      {branches.length > 1 && (
        <div className="branch-carousel-footer">
          <div className="branch-position">
            <span aria-live="polite" aria-atomic="true">
              {String(activeIdx + 1).padStart(2, "0")}{" "}
              <span>/ {String(branches.length).padStart(2, "0")}</span>
            </span>
            <div className="branch-dots" role="group">
              {branches.map((branch, idx) => (
                <button
                  key={branch.id}
                  type="button"
                  className={`branch-dot${activeIdx === idx ? " is-active" : ""}`}
                  aria-label={`${branch.title} · ${idx + 1}`}
                  aria-current={activeIdx === idx ? "true" : undefined}
                  onClick={() => scrollToBranch(idx)}
                />
              ))}
            </div>
          </div>
          <span className="branch-swipe-hint">
            {lang === "vi" ? "VUỐT ĐỂ KHÁM PHÁ" : "SWIPE TO EXPLORE"}
          </span>
          <div className="branch-arrows">
            <button
              type="button"
              className="branch-arrow"
              aria-label={viEn(lang, "Cơ sở trước", "Previous")}
              disabled={activeIdx === 0}
              onClick={() => scrollToBranch(activeIdx - 1)}
            >
              <Icon name="arrowLeft" />
            </button>
            <button
              type="button"
              className="branch-arrow"
              aria-label={viEn(lang, "Cơ sở tiếp theo", "Next")}
              disabled={activeIdx === branches.length - 1}
              onClick={() => scrollToBranch(activeIdx + 1)}
            >
              <Icon name="arrowRight" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
