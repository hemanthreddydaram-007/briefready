import type { Metadata } from "next";
import "./globals.css";
import "../styles/badges.css";

export const metadata: Metadata = {
  title: "BriefReady — Clear, Evidence-Backed Project Briefs",
  description:
    "Turn informal client requests into structured briefs with confirmed requirements, gaps, conflicts, and prioritized questions.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#F7F8FA] font-sans text-[#171923] antialiased selection:bg-[#5955D9]/15 selection:text-[#171923]">
        {children}
      </body>
    </html>
  );
}
