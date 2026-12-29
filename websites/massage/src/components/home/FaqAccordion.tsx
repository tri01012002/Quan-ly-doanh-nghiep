"use client";

import React, { useState } from "react";
import { viEn } from "@/lib/i18n";
import type { LangCode } from "@/types/spa";

export function FaqAccordion({
  items,
  lang,
}: {
  items: Array<{ question: string; answer: string }>;
  lang: LangCode;
}) {
  const [openIdx, setOpenIdx] = useState<number>(0);

  return (
    <div className="faq-list">
      {items.map((item, idx) => {
        const isOpen = openIdx === idx;
        const answerId = `home-faq-answer-${idx}`;
        return (
          <div key={`${item.question}-${idx}`} className={`fq${isOpen ? " is-open" : ""}`}>
            <button
              className="fq-q"
              type="button"
              aria-expanded={isOpen}
              aria-controls={answerId}
              onClick={() => setOpenIdx(isOpen ? -1 : idx)}
            >
              <span className="fq-n">{String(idx + 1).padStart(2, "0")}</span>
              <span>{item.question}</span>
              <span className="fq-ic" aria-hidden="true" />
            </button>
            <div className="fq-a" id={answerId} hidden={!isOpen}>
              <div>
                <p>{item.answer}</p>
              </div>
            </div>
          </div>
        );
      })}
      {items.length === 0 && (
        <p>{viEn(lang, "Thông tin sẽ được cập nhật sớm.", "More information will be available soon.")}</p>
      )}
    </div>
  );
}
