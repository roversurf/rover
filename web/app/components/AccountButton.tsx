"use client";

// Account entry next to the apps menu: the user's initial when signed in,
// a person icon otherwise. Same 36px box in every state, so nothing moves.

import Link from "next/link";
import { useEffect, useState } from "react";
import { User } from "lucide-react";
import { getMe, type Account } from "../lib/account";
import { useTranslation } from "../lib/i18n";

export default function AccountButton() {
  const { t } = useTranslation();
  const [me, setMe] = useState<Account | null>(null);
  useEffect(() => {
    getMe().then(setMe);
  }, []);
  const initial = me ? (me.name || me.email).trim().charAt(0).toLocaleUpperCase() : "";
  const label = me ? `${me.name || me.email}` : t("acct_sign_in");
  return (
    <Link href="/account" aria-label={label} title={label}
      className="w-9 h-9 shrink-0 rounded-full flex items-center justify-center hover:bg-white/10 transition-colors">
      {me ? (
        <span className="w-8 h-8 rounded-full bg-blue-600 text-white text-[14px] font-medium flex items-center justify-center select-none">
          {initial}
        </span>
      ) : (
        <User className="w-5 h-5" />
      )}
    </Link>
  );
}
