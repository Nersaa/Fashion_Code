"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { Link, useRouter } from "@/i18n/navigation";
import { type FieldErrors, post, safeNext } from "@/lib/client";

import { CheckField, Field, FormErrors, formValues } from "./forms";
import { PasswordHelp } from "./PasswordHelp";

type State = { busy: boolean; errors: FieldErrors; detail?: string };
const IDLE: State = { busy: false, errors: {} };

/** Runs a form submit against the API and keeps busy/error state.
 * The forms also have method="post": if the page's scripts did not load, the browser sends the form
 * by itself, and without it the password would end up in the address bar. */
function useSubmit() {
  const common = useTranslations("common");
  const locale = useLocale();
  const [state, setState] = useState<State>(IDLE);

  async function submit<T>(form: HTMLFormElement, path: string, body: Record<string, unknown>) {
    setState({ busy: true, errors: {} });
    const result = await post<T>(path, body, locale);
    if (!result.ok) {
      const known = Object.keys(result.errors).length || result.detail;
      setState({ busy: false, errors: result.errors, detail: known ? result.detail : common("error") });
      requestAnimationFrame(() => form.querySelector<HTMLElement>(".error")?.scrollIntoView({ block: "center" }));
    }
    return result;
  }

  return { state, submit, locale };
}

/** After signing in or up, load the next page from scratch so the whole page sees the account. */
function goAfterAuth(next: string | null, locale: string) {
  window.location.assign(safeNext(next) ?? `/${locale}/accounts/`);
}

export function LoginForm({ next }: { next: string | null }) {
  const t = useTranslations("auth");
  const { state, submit, locale } = useSubmit();
  return (
    <form
      method="post"
      className="form"
      noValidate
      onSubmit={async (event) => {
        event.preventDefault();
        const result = await submit(event.currentTarget, "auth/login/", formValues(event.currentTarget));
        if (result.ok) goAfterAuth(next, locale);
      }}
    >
      <FormErrors errors={state.errors} detail={state.detail} />
      <Field name="email" type="email" label={t("email")} autoComplete="email" errors={state.errors.username} autoFocus />
      <Field
        name="password"
        type="password"
        label={t("password")}
        autoComplete="current-password"
        errors={state.errors.password}
      />
      <button type="submit" className="btn btn--block" disabled={state.busy}>
        {t("signIn")}
      </button>
    </form>
  );
}

export function SignupForm({ next }: { next: string | null }) {
  const t = useTranslations("auth");
  const { state, submit, locale } = useSubmit();
  return (
    <form
      method="post"
      className="form"
      noValidate
      onSubmit={async (event) => {
        event.preventDefault();
        const result = await submit(event.currentTarget, "auth/signup/", formValues(event.currentTarget));
        if (result.ok) goAfterAuth(next, locale);
      }}
    >
      <FormErrors errors={state.errors} detail={state.detail} />
      <Field name="email" type="email" label={t("email")} autoComplete="email" errors={state.errors.email} autoFocus />
      <Field
        name="password1"
        type="password"
        label={t("password")}
        autoComplete="new-password"
        errors={state.errors.password1}
        help={<PasswordHelp />}
      />
      <Field
        name="password2"
        type="password"
        label={t("passwordConfirm")}
        autoComplete="new-password"
        errors={state.errors.password2}
        help={t("help.same")}
      />
      <CheckField
        name="accept_terms"
        errors={state.errors.accept_terms}
        label={t.rich("acceptTerms", {
          terms: (chunks) => (
            <Link href="/terms/" target="_blank">
              {chunks}
            </Link>
          ),
          privacy: (chunks) => (
            <Link href="/privacy/" target="_blank">
              {chunks}
            </Link>
          ),
        })}
      />
      <button type="submit" className="btn btn--block" disabled={state.busy}>
        {t("createAccount")}
      </button>
    </form>
  );
}

export function ResetRequestForm() {
  const t = useTranslations("auth");
  const router = useRouter();
  const { state, submit } = useSubmit();
  return (
    <form
      method="post"
      className="form"
      noValidate
      onSubmit={async (event) => {
        event.preventDefault();
        const result = await submit(event.currentTarget, "auth/password-reset/", formValues(event.currentTarget));
        if (result.ok) router.push("/accounts/password-reset/sent/");
      }}
    >
      <FormErrors errors={state.errors} detail={state.detail} />
      <Field name="email" type="email" label={t("email")} autoComplete="email" errors={state.errors.email} autoFocus />
      <button type="submit" className="btn btn--block" disabled={state.busy}>
        {t("sendLink")}
      </button>
    </form>
  );
}

export function NewPasswordForm({ uid, token }: { uid: string; token: string }) {
  const t = useTranslations("auth");
  const router = useRouter();
  const { state, submit } = useSubmit();
  const [expired, setExpired] = useState(false);

  if (expired) return <ExpiredLink />;
  return (
    <>
      <h1 className="h1">{t("newPasswordTitle")}</h1>
      <form
        method="post"
        className="form"
        noValidate
        onSubmit={async (event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const result = await submit(form, "auth/password-reset/confirm/", { ...formValues(form), uid, token });
          if (result.ok) router.push("/accounts/reset/done/");
          else if (result.code === "invalid_link") setExpired(true);
        }}
      >
        <FormErrors errors={state.errors} detail={state.detail} />
        <Field
          name="new_password1"
          type="password"
          label={t("newPassword")}
          autoComplete="new-password"
          errors={state.errors.new_password1}
          help={<PasswordHelp />}
          autoFocus
        />
        <Field
          name="new_password2"
          type="password"
          label={t("newPasswordConfirm")}
          autoComplete="new-password"
          errors={state.errors.new_password2}
        />
        <button type="submit" className="btn btn--block" disabled={state.busy}>
          {t("savePassword")}
        </button>
      </form>
    </>
  );
}

export function ExpiredLink() {
  const t = useTranslations("auth");
  return (
    <>
      <h1 className="h1">{t("expiredTitle")}</h1>
      <p>{t("expiredText")}</p>
      <Link className="btn" href="/accounts/password-reset/">
        {t("requestLink")}
      </Link>
    </>
  );
}
