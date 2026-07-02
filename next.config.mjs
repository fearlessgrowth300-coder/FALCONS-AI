/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Don't bundle Playwright (native deps + browsers) into the server build.
  serverExternalPackages: ["playwright", "playwright-core"],
  // Never let the browser serve a stale page shell — avoids old cached JS hitting
  // a changed API. Hashed JS/CSS chunks stay immutable, so this is cheap.
  async headers() {
    return [
      {
        source: "/",
        headers: [{ key: "Cache-Control", value: "no-store, max-age=0" }],
      },
    ];
  },
};

export default nextConfig;
