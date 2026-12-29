"use client";

import React, { useEffect, useRef, useState } from "react";
import { BookingTriggerButton } from "@/components/booking/BookingTriggerButton";
import { Icon } from "@/components/ui/Icon";
import { getHeroSlides } from "@/data/home-content";
import { viEn } from "@/lib/i18n";
import type { LangCode } from "@/types/spa";

export function HeroSlider({ lang }: { lang: LangCode }) {
  const slides = getHeroSlides(lang);
  const uspItems = [
    viEn(lang, "274 Đường 2 Tháng 9, Đà Nẵng", "274 2 Thang 9 Street, Da Nang"),
    viEn(lang, "Mở cửa mỗi ngày", "Open daily"),
    viEn(lang, "Đặt lịch trực tuyến", "Online booking"),
  ];

  const [desktopIdx, setDesktopIdx] = useState(0);
  const [mobileIdx, setMobileIdx] = useState(0);
  const touchStartX = useRef<number | null>(null);

  useEffect(() => {
    const id = window.setInterval(() => {
      setDesktopIdx((i) => (i + 1) % slides.length);
      setMobileIdx((i) => (i + 1) % slides.length);
    }, 5000);
    return () => window.clearInterval(id);
  }, [slides.length]);

  const stepDesktop = (delta: number) =>
    setDesktopIdx((i) => (i + delta + slides.length) % slides.length);
  const stepMobile = (delta: number) =>
    setMobileIdx((i) => (i + delta + slides.length) % slides.length);

  return (
    <>
      {/* Desktop Full-Bleed Hero Carousel */}
      <section
        className="hero hero-d"
        role="region"
        aria-roledescription="carousel"
        aria-label={viEn(lang, "Giới thiệu Danama Spa", "Introducing Danama Spa")}
      >
        {slides.map((slide, idx) => {
          const active = idx === desktopIdx;
          return (
            <div
              key={`${slide.imageUrl}-${idx}`}
              className={`slide${active ? " is-on" : ""}`}
              role="group"
              aria-roledescription="slide"
              aria-label={`${idx + 1} / ${slides.length}`}
              aria-hidden={!active}
            >
              <picture>
                <img
                  src={slide.imageUrl}
                  alt={slide.heading}
                  width={1920}
                  height={1280}
                  fetchPriority={active && idx === 0 ? "high" : "auto"}
                  loading={active ? "eager" : "lazy"}
                  decoding="async"
                />
              </picture>
              <div className="slide-in">
                <div className="slide-text">
                  <p className="slide-kicker">
                    {slide.kicker ||
                      viEn(lang, "Danama Spa & Massage Đà Nẵng", "Danama Spa & Massage Da Nang")}
                  </p>
                  <h2 className="slide-h">{slide.heading}</h2>
                  <p>{slide.subheading}</p>
                  <div className="slide-cta">
                    <BookingTriggerButton className="btn btn-orange">
                      <Icon name="calendar" />
                      {viEn(lang, "Đặt lịch ngay", "Book now")}
                    </BookingTriggerButton>
                    <a className="btn btn-ghost" href="#dich-vu">
                      {viEn(lang, "Xem dịch vụ", "Explore treatments")}
                    </a>
                  </div>
                  <ul className="slide-usp">
                    {uspItems.map((text, uIdx) => (
                      <li key={text}>
                        <Icon name={(["pin", "clock", "calendar"] as const)[uIdx]} />
                        {text}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          );
        })}

        <div
          className="hero-dots"
          role="group"
          aria-label={viEn(lang, "Chọn ảnh banner", "Choose banner slide")}
        >
          {slides.map((slide, idx) => (
            <button
              key={`${slide.imageUrl}-dot-${idx}`}
              type="button"
              aria-label={`${viEn(lang, "Ảnh", "Slide")} ${idx + 1}`}
              aria-current={desktopIdx === idx ? "true" : undefined}
              onClick={() => setDesktopIdx(idx)}
            />
          ))}
        </div>

        <div className="hero-arrows">
          <button
            type="button"
            className="arrow"
            onClick={() => stepDesktop(-1)}
            aria-label={viEn(lang, "Ảnh trước", "Previous slide")}
          >
            <Icon name="arrowLeft" />
          </button>
          <button
            type="button"
            className="arrow"
            onClick={() => stepDesktop(1)}
            aria-label={viEn(lang, "Ảnh tiếp theo", "Next slide")}
          >
            <Icon name="arrowRight" />
          </button>
        </div>
      </section>

      {/* Mobile Swipeable Hero Carousel */}
      <section
        className="hero hero-m"
        role="region"
        aria-roledescription="carousel"
        aria-label={viEn(lang, "Banner Danama Spa", "Danama Spa banner")}
        onTouchStart={(e) => {
          touchStartX.current = e.changedTouches[0]?.clientX ?? null;
        }}
        onTouchEnd={(e) => {
          const start = touchStartX.current;
          const end = e.changedTouches[0]?.clientX;
          touchStartX.current = null;
          if (start === null || end === undefined || Math.abs(end - start) < 45) return;
          stepMobile(end < start ? 1 : -1);
        }}
      >
        {slides.map((slide, idx) => (
          <div
            key={slide.imageUrl}
            className={`slide${idx === mobileIdx ? " is-on" : ""}`}
            role="group"
            aria-roledescription="slide"
            aria-label={`${idx + 1} / ${slides.length}`}
            aria-hidden={idx !== mobileIdx}
          >
            <img
              src={slide.imageUrl}
              alt={slide.heading}
              width={1920}
              height={1280}
              loading={idx === mobileIdx ? "eager" : "lazy"}
              decoding="async"
            />
              <div className="slide-in">
                <div className="slide-text">
                  <p className="slide-kicker">
                    {slide.kicker ||
                      viEn(lang, "Danama Spa & Massage Đà Nẵng", "Danama Spa & Massage Da Nang")}
                  </p>
                  <h2 className="slide-h">{slide.heading}</h2>
                  <p>{slide.subheading}</p>
                  <div className="slide-cta">
                    <BookingTriggerButton className="btn btn-orange">
                      <Icon name="calendar" />
                      {viEn(lang, "Đặt lịch ngay", "Book now")}
                    </BookingTriggerButton>
                    <a className="btn btn-ghost" href="#dich-vu">
                      {viEn(lang, "Xem dịch vụ", "Explore treatments")}
                    </a>
                  </div>
                  <ul className="slide-usp">
                    {uspItems.map((text, uIdx) => (
                      <li key={text}>
                        <Icon name={(["pin", "clock", "calendar"] as const)[uIdx]} />
                        {text}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
          </div>
        ))}

        <button
          type="button"
          className="hm-arrow hm-prev"
          onClick={() => stepMobile(-1)}
          aria-label={viEn(lang, "Ảnh trước", "Previous slide")}
        >
          <Icon name="arrowLeft" />
        </button>
        <button
          type="button"
          className="hm-arrow hm-next"
          onClick={() => stepMobile(1)}
          aria-label={viEn(lang, "Ảnh tiếp theo", "Next slide")}
        >
          <Icon name="arrowRight" />
        </button>
        <div
          className="hero-dots"
          role="group"
          aria-label={viEn(lang, "Chọn banner", "Choose banner slide")}
        >
          {slides.map((slide, idx) => (
            <button
              key={`${slide.imageUrl}-dot`}
              type="button"
              aria-label={`Slide ${idx + 1}`}
              aria-current={mobileIdx === idx ? "true" : undefined}
              onClick={() => setMobileIdx(idx)}
            />
          ))}
        </div>
      </section>
    </>
  );
}
