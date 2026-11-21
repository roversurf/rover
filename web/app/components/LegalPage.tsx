"use client";

import DocShell from "./DocShell";
import { useTranslation } from "../lib/i18n";
import type { LegalDoc } from "../lib/legal";

const CONTACT = process.env.NEXT_PUBLIC_CONTACT_EMAIL || "mail@turcolabs.co";

export default function LegalPage({ docs, section }: { docs: Record<"tr" | "en", LegalDoc>; section: string }) {
  const { lang } = useTranslation();
  const doc = docs[lang === "tr" ? "tr" : "en"];
  return (
    <DocShell section={section}>
      <div className="grid gap-12 lg:grid-cols-[200px_minmax(0,1fr)]">
        <aside className="hidden lg:block">
          <nav className="sticky top-8 space-y-2 text-[13px]">
            {doc.sections.map(s => (
              <a key={s.id} href={`#${s.id}`} className="block text-gray-500 hover:text-gray-200 transition-colors">{s.h}</a>
            ))}
          </nav>
        </aside>
        <article className="max-w-[68ch]">
          <h1 className="text-[32px] leading-tight font-semibold text-white">{doc.title}</h1>
          <p className="mt-2 text-[13px] text-gray-500">{lang === "tr" ? "Son güncelleme" : "Last updated"}: {doc.updated}</p>
          <p className="mt-8 text-[16px] leading-relaxed text-gray-300">{doc.intro}</p>
          {doc.sections.map(s => (
            <section key={s.id} id={s.id} className="mt-10 scroll-mt-8">
              <h2 className="text-[19px] font-semibold text-white">{s.h}</h2>
              {s.p.map((para, i) => (
                <p key={i} className="mt-3 text-[15px] leading-[1.7] text-gray-400">{para}</p>
              ))}
            </section>
          ))}
          <p className="mt-12 pt-6 border-t border-white/[0.07] text-[14px] text-gray-500">
            {lang === "tr" ? "İletişim" : "Contact"}:{" "}
            {CONTACT
              ? <a href={`mailto:${CONTACT}`} className="text-gray-300 underline underline-offset-4">{CONTACT}</a>
              : <a href="https://github.com/roversurf" className="text-gray-300 underline underline-offset-4">github.com/roversurf</a>}
          </p>
        </article>
      </div>
    </DocShell>
  );
}
