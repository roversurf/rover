"use client";

// Shared frame for the product pages (Developers, Account, Terms, Privacy):
// a plain top bar, a readable content column and one footer. Deliberately
// quiet: neutral colours, 1px borders, no gradients or glow.

import Link from "next/link";
import Image from "next/image";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { clsx } from "clsx";
import { APP } from "../config";
import { useTranslation } from "../lib/i18n";
import { getMe, type Account } from "../lib/account";

export default function DocShell({ section, children, wide = false }: { section: string; children: React.ReactNode; wide?: boolean }) {
  const { t } = useTranslation();
  const pathname = usePathname();
  const [me, setMe] = useState<Account | null | undefined>(undefined);

  useEffect(() => {
    getMe().then(setMe);
  }, []);

  const nav = [
    { href: "/developers", label: t("developers") },
    { href: "/docs", label: t("docs_nav_title") },
  ];

  return (
    <div className="min-h-screen flex flex-col bg-[#0b0b0c] text-gray-200 antialiased">
      <header className="border-b border-white/[0.07]">
        <div className={clsx("mx-auto px-5 h-14 flex items-center gap-6", wide ? "max-w-6xl" : "max-w-5xl")}>
          <Link href="/" draggable={false} className="flex items-center gap-2 shrink-0 select-none" aria-label="Rover">
            <Image src="/rover-logo.png" alt="" width={22} height={22} draggable={false} className="rounded select-none" />
            <span className="text-[15px] font-semibold text-white">Rover</span>
          </Link>
          <span className="text-gray-600">/</span>
          <span className="text-[14px] text-gray-300">{section}</span>
          <nav className="ml-auto hidden sm:flex items-center gap-5 text-[14px]">
            {nav.map(n => (
              <Link key={n.href} href={n.href}
                className={clsx("transition-colors", pathname === n.href ? "text-white" : "text-gray-400 hover:text-white")}>
                {n.label}
              </Link>
            ))}
          </nav>
          <Link href="/account"
            className="ml-auto sm:ml-0 text-[13px] px-3 h-8 inline-flex items-center rounded-md border border-white/[0.12] text-gray-200 hover:bg-white/[0.05] transition-colors max-w-[180px] truncate">
            {me === undefined ? "…" : me ? me.email : t("acct_sign_in")}
          </Link>
        </div>
      </header>

      {/* flex-1 keeps the footer at the bottom of the window on short pages */}
      <main className={clsx("flex-1 w-full mx-auto px-5 py-12", wide ? "max-w-6xl" : "max-w-5xl")}>{children}</main>

      <footer className="border-t border-white/[0.07]">
        <div className={clsx("mx-auto px-5 py-8 flex flex-wrap gap-x-6 gap-y-3 text-[13px] text-gray-500", wide ? "max-w-6xl" : "max-w-5xl")}>
          <span>© {new Date().getFullYear()} {APP.company1}</span>
          <Link href="/privacy" className="hover:text-gray-300">{t("privacy_label")}</Link>
          <Link href="/terms" className="hover:text-gray-300">{t("terms_label")}</Link>
          <Link href="/developers" className="hover:text-gray-300">{t("developers")}</Link>
          <Link href="/docs" className="hover:text-gray-300">{t("docs_nav_title")}</Link>
          <a href="https://github.com/roversurf" target="_blank" rel="noopener noreferrer" className="hover:text-gray-300">GitHub</a>
          <a href="https://x.com/roveric0" target="_blank" rel="noopener noreferrer" className="hover:text-gray-300">X</a>
        </div>
      </footer>
    </div>
  );
}

export function CodeBlock({ code, label }: { code: string; label?: string }) {
  const { t } = useTranslation();
  const [copied, setCopied] = useState(false);
  return (
    <div className="rounded-lg border border-white/[0.08] bg-[#111113] overflow-hidden">
      <div className="flex items-center justify-between px-4 h-9 border-b border-white/[0.06] text-[12px] text-gray-500">
        <span>{label}</span>
        <button
          onClick={() => { navigator.clipboard.writeText(code); setCopied(true); setTimeout(() => setCopied(false), 1500); }}
          className="hover:text-gray-200 transition-colors">
          {copied ? "✓" : t("dev2_copy")}
        </button>
      </div>
      <pre className="px-4 py-3 text-[13px] leading-relaxed text-gray-200 overflow-x-auto font-mono"><code>{code}</code></pre>
    </div>
  );
}
