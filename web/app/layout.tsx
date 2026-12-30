import type { Metadata } from "next";
import { Red_Hat_Display, Red_Hat_Mono, Red_Hat_Text } from "next/font/google";
import type { ReactNode } from "react";
import "./globals.css";

const display = Red_Hat_Display({ subsets: ["latin"], variable: "--display" });
const text = Red_Hat_Text({ subsets: ["latin"], variable: "--text" });
const mono = Red_Hat_Mono({ subsets: ["latin"], variable: "--mono" });

export const metadata: Metadata = {
  title: { default: "Throughline", template: "%s · Throughline" },
  description: "Understand a TypeScript codebase by asking it questions. Every step links to the real line of code.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${display.variable} ${text.variable} ${mono.variable}`}>
      <body>{children}</body>
    </html>
  );
}
