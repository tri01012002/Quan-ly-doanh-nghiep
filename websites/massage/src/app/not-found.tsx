import React from "react";
import Link from "next/link";
import { Header } from "@/components/layout/Header";
import { Footer } from "@/components/layout/Footer";

export default function NotFound() {
  return (
    <>
      <Header lang="vi" />
      <main className="pd-locale-main flex min-h-[70vh] items-center justify-center px-6 py-28">
        <div className="max-w-lg rounded-3xl border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-10 text-center shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-[0.26em] text-[color:var(--dn-clay-600)]">
            DANAMA · 404
          </p>
          <h1 className="mt-2 font-serif text-5xl font-semibold text-[color:var(--dn-cocoa-950)]">
            Không tìm thấy trang
          </h1>
          <p className="mt-3 text-sm text-[color:var(--dn-umber)]">
            Trang bạn yêu cầu không tồn tại hoặc đã được di chuyển. Vui lòng quay
            về trang chủ hoặc xem danh sách liệu trình tại spa.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <Link
              href="/vi"
              className="inline-flex min-h-11 items-center rounded-full bg-[linear-gradient(135deg,var(--dn-clay-500),var(--dn-clay-700))] px-6 text-sm font-bold text-[color:var(--dn-ivory)] hover:brightness-105"
            >
              Về trang chủ (VI)
            </Link>
            <Link
              href="/"
              className="inline-flex min-h-11 items-center rounded-full border border-[var(--dn-cocoa-950)] px-6 text-sm font-semibold text-[color:var(--dn-cocoa-950)] hover:bg-[var(--dn-cocoa-950)] hover:text-[color:var(--dn-ivory)]"
            >
              English Home
            </Link>
          </div>
        </div>
      </main>
      <Footer lang="vi" />
    </>
  );
}
