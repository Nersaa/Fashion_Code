import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

// Django serves the admin, the JSON API, uploaded photos, shop redirects, Stripe and Telegram webhooks.
// The browser only ever talks to this server; these paths are passed through to Django,
// so cookies stay first-party and no CORS is needed. On a server nginx can route them
// to Django directly instead (see README).
const DJANGO_URL = (process.env.DJANGO_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");

const withSlash = (prefix: string) => [
  { source: `/${prefix}/`, destination: `${DJANGO_URL}/${prefix}/` },
  { source: `/${prefix}/:path*/`, destination: `${DJANGO_URL}/${prefix}/:path*/` },
];
const files = (prefix: string) => ({ source: `/${prefix}/:path*`, destination: `${DJANGO_URL}/${prefix}/:path*` });

const nextConfig: NextConfig = {
  // Django URLs end with a slash; the site keeps the same addresses
  trailingSlash: true,
  // A self-contained server for the Docker image (frontend/Dockerfile)
  output: "standalone",
  poweredByHeader: false,
  // Keep `next dev` from writing extra files into the project
  agentRules: false,
  experimental: { agentUpgrade: false },
  // The dev site also opens as 127.0.0.1:3000; without this `next dev` blocks live reload there
  allowedDevOrigins: ["127.0.0.1"],
  images: {
    // Covers and profile photos come from Django's /media/ and are resized here.
    // Photos of pieces in paid looks need the visitor's session, so they are shown unoptimized.
    localPatterns: [{ pathname: "/media/**", search: "" }],
  },
  async rewrites() {
    return {
      beforeFiles: [
        ...withSlash("api"),
        ...withSlash("admin"),
        ...withSlash("go"),
        ...withSlash("billing/webhook"),
        ...withSlash("telegram/webhook"),
        // Stripe sends buyers who paid from the bot back here; Django checks the payment
        ...withSlash("telegram/paid"),
        files("static"),
        files("media"),
        files("private-media"),
      ],
    };
  },
};

export default createNextIntlPlugin("./src/i18n/request.ts")(nextConfig);
