"use client";

import LegalPage from "../components/LegalPage";
import { TERMS } from "../lib/legal";
import { useTranslation } from "../lib/i18n";

export default function TermsPage() {
  const { t } = useTranslation();
  return <LegalPage docs={TERMS} section={t("terms_label")} />;
}
