"use client";

import LegalPage from "../components/LegalPage";
import { PRIVACY } from "../lib/legal";
import { useTranslation } from "../lib/i18n";

export default function PrivacyPage() {
  const { t } = useTranslation();
  return <LegalPage docs={PRIVACY} section={t("privacy_label")} />;
}
