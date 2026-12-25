import { networkInterfaces } from "node:os";

import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

// Django serves the admin, the JSON API, uploaded photos, shop redirects, mono and Telegram webhooks.
// The browser only ever talks to this server; these paths are passed through to Django,
// so cookies stay first-party and no CORS is needed. On a server nginx can route them
// to Django directly instead (see README).
const DJANGO_URL = (process.env.DJANGO_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");
// The admin's address: the same ADMIN_PATH as Django's (backend/.env). On a server, hard to guess.
const ADMIN_PATH = (process.env.ADMIN_PATH ?? "admin").replace(/^\/+|\/+$/g, "") || "admin";

const withSlash = (prefix: string) => [
  { source: `/${prefix}/`, destination: `${DJANGO_URL}/${prefix}/` },
  { source: `/${prefix}/:path*/`, destination: `${DJANGO_URL}/${prefix}/:path*/` },
];
const files = (prefix: string) => ({ source: `/${prefix}/:path*`, destination: `${DJANGO_URL}/${prefix}/:path*` });

const isDev = process.env.NODE_ENV !== "production";

/** This computer's addresses in the home network, e.g. 192.168.1.3 (`next dev` prints one as "Network"). */
const homeAddresses = () =>
  Object.values(networkInterfaces())
    .flatMap((list) => list ?? [])
    .filter((item) => item.family === "IPv4" && !item.internal)
    .map((item) => item.address);

// What the site's pages may load. Everything comes from this server: fonts are self-hosted by
// next/font, photos come from Django's /media/ through this server. Inline scripts and styles are
// Next.js's own (no nonce for now); `eval` and the live-reload socket are needed only by `next dev`.
const CONTENT_SECURITY_POLICY = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self'",
  `connect-src 'self'${isDev ? " ws: wss:" : ""}`,
  "frame-src 'none'",
  "frame-ancestors 'none'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  ...(isDev ? [] : ["upgrade-insecure-requests"]),
].join("; ");

const SECURITY_HEADERS = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()" },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  ...(isDev ? [] : [{ key: "Strict-Transport-Security", value: "max-age=31536000" }]),
];

// Paths Django answers itself: it sends its own headers there (the admin has its own scripts)
const DJANGO_PATHS = `api|${ADMIN_PATH}|static|media|private-media|go|billing/mono|telegram`;

const nextConfig: NextConfig = {
  // Django URLs end with a slash; the site keeps the same addresses
  trailingSlash: true,
  // A self-contained server for the Docker image (frontend/Dockerfile)
  output: "standalone",
  poweredByHeader: false,
  // Keep `next dev` from writing extra files into the project
  agentRules: false,
  experimental: { agentUpgrade: false },
  // The dev site also opens as 127.0.0.1:3000 and, from a phone on the same Wi-Fi, by this computer's
  // address. Without this `next dev` blocks its scripts there and no form or menu works.
  allowedDevOrigins: isDev ? ["127.0.0.1", ...homeAddresses()] : [],
  images: {
    // Covers and profile photos come from Django's /media/ and are resized here.
    // Photos of pieces in paid looks need the visitor's session, so they are shown unoptimized.
    localPatterns: [{ pathname: "/media/**", search: "" }],
  },
  async headers() {
    return [
      {
        source: `/((?!${DJANGO_PATHS}).*)`,
        headers: [...SECURITY_HEADERS, { key: "Content-Security-Policy", value: CONTENT_SECURITY_POLICY }],
      },
    ];
  },
  async rewrites() {
    return {
      beforeFiles: [
        ...withSlash("api"),
        ...withSlash(ADMIN_PATH),
        ...withSlash("go"),
        ...withSlash("billing/mono"),
        ...withSlash("telegram/webhook"),
        // mono sends buyers who paid from the bot back here; Django checks the payment
        ...withSlash("telegram/paid"),
        files("static"),
        files("media"),
        files("private-media"),
      ],
    };
  },
};

export default createNextIntlPlugin("./src/i18n/request.ts")(nextConfig);
