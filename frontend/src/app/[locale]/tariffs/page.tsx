import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Plans } from "@/components/Plans";
import { Services } from "@/components/Services";
import { apiGet } from "@/lib/api";
import type { Offer } from "@/lib/types";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("nav");
  return { title: t("plans") };
}

export default async function TariffsPage() {
  const [offer, t] = await Promise.all([apiGet<Offer>("offer/"), getTranslations("home")]);
  return (
    <>
      <section className="section section--tint">
        <div className="wrap">
          <div className="section__head">
            <p className="eyebrow">{t("plansEyebrow")}</p>
            <h1 className="h1">{t("plansTitle")}</h1>
            <p className="lead">{t("plansLead")}</p>
          </div>
          <Plans offer={offer} />
        </div>
      </section>

      {offer.services.length || offer.digital.length ? (
        <section className="section" id="services">
          <div className="wrap">
            <div className="section__head">
              <p className="eyebrow">{t("servicesEyebrow")}</p>
              <h2 className="h2">{t("servicesTitle")}</h2>
            </div>
            <Services services={offer.services} digital={offer.digital} />
          </div>
        </section>
      ) : null}
    </>
  );
}
