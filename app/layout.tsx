import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "FalconForge — Prompt to 3D website",
  description: "Type a prompt, get a live cinematic 3D website powered by Claude.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
