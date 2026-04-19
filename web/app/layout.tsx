import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import SettingsListener from "./components/SettingsListener";
import BetaBanner from "./components/BetaBanner";
import ErrorBoundary from "./components/ErrorBoundary";
import ServiceWorkerRegistration from "./components/ServiceWorkerRegistration";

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
        <link rel="manifest" href="/manifest.json" />
        <meta name="theme-color" content="#8ab4f8" />
        <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=5" />
        <link rel="preload" href="/rover-logo.png" as="image" />
        <link rel="preload" href="/_next/static/media/4cf2300e9c8272f7-s.p.woff2" as="font" type="font/woff2" crossOrigin="anonymous" />
        <link rel="preload" href="/_next/static/media/93f479601ee12b01-s.p.woff2" as="font" type="font/woff2" crossOrigin="anonymous" />
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className={`${geistSans.variable} ${geistMono.variable} antialiased`} suppressHydrationWarning>
        <div style={{ position: 'absolute', width: 0, height: 0, overflow: 'hidden', opacity: 0 }} aria-hidden="true" className="font-sans font-mono text-transparent">fonts_preload_fix</div>
        <ErrorBoundary>
          <ServiceWorkerRegistration />
          <BetaBanner />
          <SettingsListener />
          {children}
        </ErrorBoundary>
        <style dangerouslySetInnerHTML={{ __html: `nextjs-portal, [data-nextjs-toast] { display: none !important; }` }} />
      </body>
    </html>
  );
}
