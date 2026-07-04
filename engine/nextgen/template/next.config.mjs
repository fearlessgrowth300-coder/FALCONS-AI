/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Keep `next build` (compile) and `next lint` as two INDEPENDENT gates so the
  // repair loop can require both to pass separately.
  eslint: { ignoreDuringBuilds: true },
};
export default nextConfig;
