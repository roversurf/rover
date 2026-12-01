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
  title: "Rover",
  description: "Rover is a privacy-first search engine with AI-powered results, dictionary, knowledge panels, and multi-language support.",
};

// Blocking script that runs BEFORE first paint to apply saved theme.
// This prevents the white flash on F5 by reading localStorage synchronously
// and applying the correct class before CSS evaluates.
const themeScript = `
(function() {
  try {
    var isRoveric = window.location.pathname.indexOf('/roveric') === 0;
    // Roveric applies no settings at all: always its own plain dark look.
    var s = isRoveric ? { theme: 'dark' } : JSON.parse(localStorage.getItem('rover_settings') || '{}');
    var t = s.theme || 'system';
    
    // Default to dark unless light
    var isDark = true;
    if (t === 'light' || (t === 'system' && !window.matchMedia('(prefers-color-scheme: dark)').matches)) {
      isDark = false;
    }
    
    if (!isDark) {
      document.documentElement.classList.remove('dark');
    }
    
    // Add specific theme class
    var themes = ['midnight', 'graphite', 'nordic', 'terminal', 'high-contrast', 'frosted', 'twilight'];
    if (themes.includes(t)) {
      document.documentElement.classList.add('theme-' + t);
    }
    
    // Apply accent color - use correct default per platform
    var defaultAccent = isRoveric ? 'emerald' : 'blue';
    var ac = s.accentColor || defaultAccent;
    var cmap = {
      blue: "#3b82f6", purple: "#8b5cf6", pink: "#ec4899", red: "#ef4444", 
      orange: "#f97316", yellow: "#eab308", green: "#22c55e", teal: "#14b8a6", 
      emerald: "#10b981", white: "#ffffff", black: "#000000"
    };
    document.documentElement.style.setProperty('--accent-color', cmap[ac] || ac);

    // Apply font family
    var font = s.fontFamily || 'Inter';
    var fmap = {
      "Inter": "var(--font-geist-sans), arial, sans-serif",
      "Roboto": "'Roboto', arial, sans-serif",
      "Open Sans": "'Open Sans', arial, sans-serif",
      "Lato": "'Lato', arial, sans-serif",
      "Montserrat": "'Montserrat', arial, sans-serif",
      "Poppins": "'Poppins', arial, sans-serif",
      "Oswald": "'Oswald', arial, sans-serif",
      "Source Sans Pro": "'Source Sans Pro', arial, sans-serif",
      "Slabo 27px": "'Slabo 27px', serif",
      "Raleway": "'Raleway', arial, sans-serif",
      "PT Sans": "'PT Sans', arial, sans-serif",
      "Merriweather": "'Merriweather', serif",
      "Nunito": "'Nunito', arial, sans-serif",
      "Playfair Display": "'Playfair Display', serif",
      "Rubik": "'Rubik', arial, sans-serif",
      "Lora": "'Lora', serif",
      "Work Sans": "'Work Sans', arial, sans-serif",
      "Fira Sans": "'Fira Sans', arial, sans-serif",
      "Quicksand": "'Quicksand', arial, sans-serif",
      "Karla": "'Karla', arial, sans-serif",
      "Serif": "ui-serif, Georgia, Cambria, 'Times New Roman', Times, serif",
      "Monospace": "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace",
      "Comic Sans MS": "'Comic Sans MS', 'Chalkboard SE', 'Comic Neue', cursive"
    };
    document.documentElement.style.setProperty('--user-font', fmap[font] || fmap['Inter']);

    // Apply layout settings
    if (s.pageWidth === "Tam Ekran") {
        document.documentElement.setAttribute("data-width", "full");
    }
    if (s.cornerRounding === "Keskin (0px)") {
        document.documentElement.setAttribute("data-radius", "sharp");
    } else if (s.cornerRounding === "Çok Oval (24px)") {
        document.documentElement.setAttribute("data-radius", "round");
    }
    if (s.glassmorphism === false) {
        document.documentElement.setAttribute("data-glass", "false");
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
