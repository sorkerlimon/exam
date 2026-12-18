import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* Allow opening the Next.js app via LAN IP (e.g. phone / http://192.168.x.x:3000).
     Without this, /_next/hmr is blocked and the page looks fine but clicks do nothing. */
  allowedDevOrigins: [
    "192.168.50.48",
    "127.0.0.1",
    "localhost",
  ],
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
