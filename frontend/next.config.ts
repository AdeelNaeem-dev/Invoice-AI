import type { NextConfig } from "next";

// The hosted copy (see Dockerfile) serves the API through this server, behind one password.
const hosted = process.env.NEXT_PUBLIC_HOSTED === "1";
const apiPort = process.env.API_PORT ?? "8000";

const nextConfig: NextConfig = {
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  ...(hosted && {
    output: "standalone",
    experimental: { proxyClientMaxBodySize: "12mb" }, // above the 10 MB upload limit
    rewrites: async () => [{ source: "/api/:path*", destination: `http://127.0.0.1:${apiPort}/api/:path*` }],
  }),
};

export default nextConfig;
