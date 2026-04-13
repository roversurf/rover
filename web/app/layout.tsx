import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import SettingsListener from "./components/SettingsListener";
import BetaBanner from "./components/BetaBanner";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Rover — Search Engine",
  description: "Rover is a privacy-first search engine with AI-powered results, dictionary, knowledge panels, and multi-language support.",
};

// Blocking script that runs BEFORE first paint to apply saved theme.
// This prevents the white flash on F5 by reading localStorage synchronously
// and applying the correct class before CSS evaluates.
const themeScript = `
(function() {
  try {
    var s = JSON.parse(localStorage.getItem('rover_settings') || '{}');
    var t = s.theme || 'dark';
    if (t === 'light') {
      document.documentElement.classList.remove('dark');
    } else if (t === 'system') {
      if (!window.matchMedia('(prefers-color-scheme: dark)').matches) {
        document.documentElement.classList.remove('dark');
      }
    }
  } catch(e) {}
})();
`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className={`${geistSans.variable} ${geistMono.variable} antialiased`} suppressHydrationWarning>
        <div style={{ position: 'absolute', width: 0, height: 0, overflow: 'hidden', opacity: 0 }} aria-hidden="true" className="font-sans font-mono text-transparent">fonts_preload_fix</div>
        <BetaBanner />
        <SettingsListener />
        {children}
        <style dangerouslySetInnerHTML={{ __html: `nextjs-portal, [data-nextjs-toast] { display: none !important; }` }} />
      </body>
    </html>
  );
}
