import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
    },
  },
  // Other websites must not show the Studio, or they could trick owners into clicking things in it.
  // Chat pages set their own rule in proxy.ts.
  headers: async () => [
    {
      source: "/((?!c/).*)",
      headers: [{ key: "Content-Security-Policy", value: "frame-ancestors 'none'" }],
    },
  ],
  experimental: {
    // Files can be 10 MB, and the form around them adds a little. Both limits are needed:
    // the second one would otherwise cut a file short without an error.
    serverActions: { bodySizeLimit: "11mb" },
    proxyClientMaxBodySize: "11mb",
  },
};

export default nextConfig;
