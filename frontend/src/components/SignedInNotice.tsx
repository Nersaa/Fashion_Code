import { getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";

import { SignOutButton } from "./SignOutButton";

/** Shown on the sign-in and sign-up pages to someone who is already signed in: instead of
 *  quietly sending them to the account, it says so and offers to sign out first. */
export async function SignedInNotice({ title, email }: { title: string; email: string }) {
  const t = await getTranslations("auth");
  return (
    <section className="section">
      <div className="wrap narrow">
        <h1 className="h1">{title}</h1>
        <div className="patch">
          <p>{t("signedInAs", { email })}</p>
          <p className="muted">{t("switchLead")}</p>
          <div className="actions">
            <Link className="btn" href="/accounts/">
              {t("toAccount")}
            </Link>
            <SignOutButton label={t("signOutToSwitch")} className="btn btn--line" stay />
          </div>
        </div>
      </div>
    </section>
  );
}
