"use client";

import { useLocale } from "next-intl";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { post } from "@/lib/client";

/** stay: remain on the same page (it shows its signed-out version), else go to the home page. */
export function SignOutButton({
  label,
  className = "linklike",
  stay = false,
}: {
  label: string;
  className?: string;
  stay?: boolean;
}) {
  const locale = useLocale();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  return (
    <button
      type="button"
      className={className}
      disabled={busy}
      onClick={async () => {
        setBusy(true);
        await post("auth/logout/", {}, locale);
        // Fetch the page again from the server, so every part of it forgets the account
        if (!stay) router.push(`/${locale}/`);
        router.refresh();
      }}
    >
      {label}
    </button>
  );
}
