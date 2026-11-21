"use client";

// Top bar for Rover's apps (Mail, Storage): app identity on the left, a way
// back to search and the signed-in account on the right.

import Link from "next/link";
import { useTranslation } from "../lib/i18n";

export default function AppBar({ logo, name, email, children }: { logo: string; name: string; email?: string; children?: React.ReactNode }) {
  const { t } = useTranslation();
  return (
    <header className="h-14 shrink-0 border-b border-white/[0.07] flex items-center gap-4 px-4">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={logo} alt="" draggable={false} className="w-7 h-7 select-none" />
      <span className="text-[16px] font-semibold text-white whitespace-nowrap">{name}</span>
      <div className="flex-1 min-w-0 flex justify-center">{children}</div>
      <Link href="/" className="hidden sm:inline text-[13px] text-gray-400 hover:text-white">{t("app_back_to_search")}</Link>
      {email && <Link href="/account" className="text-[13px] px-3 h-8 inline-flex items-center rounded-md border border-white/[0.12] text-gray-300 hover:bg-white/[0.05] max-w-[200px] truncate">{email}</Link>}
    </header>
  );
}
