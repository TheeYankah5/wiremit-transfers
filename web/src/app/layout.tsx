import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import type { ReactNode } from "react";
import "./globals.css";
import DemoPhone from "@/components/DemoPhone";
import { SessionProvider } from "@/lib/session";

const geist = Geist({ variable: "--font-geist", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: "Wiremit", template: "%s · Wiremit" },
  description: "Send money to anyone with a phone number.",
  robots: { index: false },
};

export const viewport: Viewport = { themeColor: "#15803d", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${geist.variable} ${geistMono.variable} antialiased`} suppressHydrationWarning>
      <body>
        <SessionProvider>
          {children}
          <DemoPhone />
        </SessionProvider>
      </body>
    </html>
  );
}
