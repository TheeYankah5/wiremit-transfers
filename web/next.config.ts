import type { NextConfig } from "next";

// With Docker, nginx sends API paths to the API before they get here. These rewrites are for `npm run dev`.
const API = process.env.API_PROXY_TARGET ?? "http://localhost:8088";

// What the browser may load and where it may send data: this site, and nowhere else. Next.js needs its inline scripts.
const CSP = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  "object-src 'none'",
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
].join("; ");

const nextConfig: NextConfig = {
  output: "standalone", // a self-contained server for the Docker image
  poweredByHeader: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return ["/quotes", "/customers", "/customers/:path*", "/transfers", "/transfers/:path*"].map((source) => ({ source, destination: `${API}${source}` }));
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
          // The dev server needs eval for hot reloading, so the policy applies to real builds only.
          ...(process.env.NODE_ENV === "production" ? [{ key: "Content-Security-Policy", value: CSP }] : []),
        ],
      },
    ];
  },
};

export default nextConfig;
