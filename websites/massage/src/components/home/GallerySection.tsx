"use client";

import React, { useEffect, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { SPACE_GALLERY } from "@/data/home-content";
import type { LangCode } from "@/types/spa";

export function GallerySection({ lang }: { lang: LangCode }) {
  const [lightboxIdx, setLightboxIdx] = useState<number | null>(null);
  const isVi = lang === "vi";

  useEffect(() => {
    if (lightboxIdx === null) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setLightboxIdx(null);
      if (e.key === "ArrowRight") {
        setLightboxIdx((i) => (i === null ? null : (i + 1) % SPACE_GALLERY.length));
      }
      if (e.key === "ArrowLeft") {
        setLightboxIdx((i) =>
          i === null ? null : (i - 1 + SPACE_GALLERY.length) % SPACE_GALLERY.length
        );
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [lightboxIdx]);

  return (
    <>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:gap-4">
        {SPACE_GALLERY.map((photo, idx) => {
          const caption = isVi ? photo.captionVi : photo.captionEn;
          return (
            <button
              key={photo.src}
              type="button"
              onClick={() => setLightboxIdx(idx)}
              className="group relative aspect-[4/3] cursor-pointer overflow-hidden rounded-[20px] border border-[var(--dn-stone)] bg-[var(--dn-cocoa-950)] text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--dn-clay-600)]"
            >
              <img
                src={photo.src}
                alt={caption}
                loading="lazy"
                decoding="async"
                className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
              />
              <div className="pointer-events-none absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/75 via-black/25 to-transparent p-3.5 opacity-95 transition group-hover:opacity-100">
                <span className="block text-xs font-medium text-white/95">{caption}</span>
              </div>
            </button>
          );
        })}
      </div>

      {lightboxIdx !== null && (
        <div
          className="fixed inset-0 z-[200] flex items-center justify-center bg-black/88 p-4 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
          onClick={(e) => {
            if (e.target === e.currentTarget) setLightboxIdx(null);
          }}
        >
          <button
            type="button"
            onClick={() => setLightboxIdx(null)}
            aria-label="Close"
            className="absolute right-5 top-5 flex h-11 w-11 cursor-pointer items-center justify-center rounded-full border border-white/20 bg-white/10 text-white hover:bg-white/20"
          >
            <Icon name="close" />
          </button>

          <button
            type="button"
            onClick={() =>
              setLightboxIdx((i) =>
                i === null ? null : (i - 1 + SPACE_GALLERY.length) % SPACE_GALLERY.length
              )
            }
            aria-label="Previous"
            className="absolute left-4 top-1/2 flex h-11 w-11 -translate-y-1/2 cursor-pointer items-center justify-center rounded-full border border-white/20 bg-white/10 text-white hover:bg-white/20"
          >
            <Icon name="arrowLeft" />
          </button>

          <figure className="max-h-[86vh] max-w-4xl text-center">
            <img
              src={SPACE_GALLERY[lightboxIdx].src}
              alt={
                isVi
                  ? SPACE_GALLERY[lightboxIdx].captionVi
                  : SPACE_GALLERY[lightboxIdx].captionEn
              }
              className="max-h-[76vh] w-auto rounded-2xl object-contain shadow-2xl"
            />
            <figcaption className="mt-3 text-sm text-white/85">
              {isVi
                ? SPACE_GALLERY[lightboxIdx].captionVi
                : SPACE_GALLERY[lightboxIdx].captionEn}{" "}
              ({lightboxIdx + 1} / {SPACE_GALLERY.length})
            </figcaption>
          </figure>

          <button
            type="button"
            onClick={() =>
              setLightboxIdx((i) => (i === null ? null : (i + 1) % SPACE_GALLERY.length))
            }
            aria-label="Next"
            className="absolute right-4 top-1/2 flex h-11 w-11 -translate-y-1/2 cursor-pointer items-center justify-center rounded-full border border-white/20 bg-white/10 text-white hover:bg-white/20"
          >
            <Icon name="arrowRight" />
          </button>
        </div>
      )}
    </>
  );
}
