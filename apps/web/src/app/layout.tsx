import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Arkheaven",
  description: "AI assistants for small businesses",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="bg-white font-sans text-neutral-900 antialiased">{children}</body>
    </html>
  );
}
