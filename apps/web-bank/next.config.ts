import path from "node:path";
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Separate build folder per instance when running two dev servers side by side (e.g. NEXT_DIST_DIR=.next-test).
  distDir: process.env.NEXT_DIST_DIR || ".next",
  output: "standalone",
  // Monorepo: trace files from the repository root so the standalone bundle includes workspace packages.
  outputFileTracingRoot: path.join(__dirname, "../../"),
  // Shared packages ship TypeScript source (no build step).
  transpilePackages: ["@tradeeagle/ui", "@tradeeagle/api-client"],
  poweredByHeader: false,
  webpack: (config) => {
    // pdf.js references an optional Node canvas implementation that must never be bundled for the browser.
    config.resolve = config.resolve ?? {};
    config.resolve.alias = { ...(config.resolve.alias ?? {}), canvas: false };
    return config;
  },
};

export default nextConfig;
