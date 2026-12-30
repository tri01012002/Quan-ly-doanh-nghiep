import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  devIndicators: false,
  output: "standalone",
  poweredByHeader: false,
  staticPageGenerationTimeout: 300, // small machines need longer than the usual 60 s
  images: {
    unoptimized: true,
    remotePatterns: [
      { protocol: "https", hostname: "massage.danama.com.vn" },
      { protocol: "https", hostname: "lh3.googleusercontent.com" },
    ],
  },
  async headers() {
    const safe = {
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        // Until the site has its own domain, search engines stay out (SITE_PUBLIC=1 when it is built for the domain).
        ...(process.env.SITE_PUBLIC === "1" ? [] : [{ key: "X-Robots-Tag", value: "noindex" }]),
      ],
    };
    return [safe, ...["/images/:path*", "/flags/:path*"].map((source) => ({
      source,
      headers: [
        { key: "Cache-Control", value: "public, max-age=3600, stale-while-revalidate=86400" },
      ],
    }))];
  },
  async redirects() {
    return [
      {
        source: "/",
        destination: "/vi",
        permanent: true,
      },
      {
        source: "/vn",
        destination: "/vi",
        permanent: true,
      },
      {
        source: "/vn/:path*",
        destination: "/vi/:path*",
        permanent: true,
      },
      {
        source: "/:lang(vi|en|ko|zh|ja|ru)/tin-tuc/massage-vo-nguyen-giap-da-nang",
        destination: "/:lang/tin-tuc/massage-duong-2-thang-9-da-nang",
        permanent: true,
      },
      {
        source: "/tin-tuc/massage-vo-nguyen-giap-da-nang",
        destination: "/tin-tuc/massage-duong-2-thang-9-da-nang",
        permanent: true,
      },
    ];
  },
  async rewrites() {
    return {
      beforeFiles: [
        // Canonical Korean prefix "/kr" -> internal "/ko"
        {
          source: "/kr",
          destination: "/ko",
        },
        {
          source: "/kr/:path*",
          destination: "/ko/:path*",
        },
        // Unprefixed English single-segment paths ("/dich-vu", "/bamboo-massage", etc.)
        {
          source:
            "/:slug((?!(?:api|_next|images|flags|vi|en|ko|kr|zh|ja|ru|vn|favicon\\.ico|robots\\.txt|sitemap\\.xml)(?:/|$))[^./]+)",
          destination: "/en/:slug",
        },
        // Unprefixed English nested paths ("/tin-tuc/benefits-of-full-body-massage")
        {
          source:
            "/:first((?!(?:api|_next|images|flags|vi|en|ko|kr|zh|ja|ru|vn)(?:/|$))[^./]+)/:rest*",
          destination: "/en/:first/:rest*",
        },
      ],
    };
  },
};

export default nextConfig;
