import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The site has one search page per vertical; the home page is the car search.
  async redirects() {
    return [{ source: "/", destination: "/cars", permanent: false }];
  },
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
