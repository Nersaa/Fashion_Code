import { useTranslations } from "next-intl";

/** The rules Django checks (AUTH_PASSWORD_VALIDATORS in config/settings.py). */
export function PasswordHelp() {
  const t = useTranslations("auth.help");
  return (
    <ul>
      <li>{t("similar")}</li>
      <li>{t("length")}</li>
      <li>{t("common")}</li>
      <li>{t("numeric")}</li>
    </ul>
  );
}
