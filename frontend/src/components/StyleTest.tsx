"use client";

import { useLocale, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { post } from "@/lib/client";
import type { TestQuestion } from "@/lib/types";

import { Errors } from "./forms";

type Screen = "start" | "question" | "ready";

/** One question per screen. Every answer is saved at once, so the test can be left and continued;
 *  the result is counted by Django after the last one. */
export function StyleTest({ id, questions }: { id: number; questions: TestQuestion[] }) {
  const t = useTranslations("styleTest");
  const common = useTranslations("common");
  const locale = useLocale();
  const router = useRouter();
  const total = questions.length;

  const [answers, setAnswers] = useState<Record<number, number>>(() =>
    Object.fromEntries(questions.flatMap((q) => (q.answer === null ? [] : [[q.id, q.answer]]))),
  );
  const done = questions.filter((q) => q.id in answers).length;
  const firstOpen = questions.findIndex((q) => !(q.id in answers));

  const [screen, setScreen] = useState<Screen>("start");
  const [index, setIndex] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  // The next question is read out and scrolled to, as a new page would be
  useEffect(() => {
    if (screen !== "start") heading.current?.focus();
  }, [screen, index]);

  function show(next: number) {
    setError(null);
    setIndex(next);
    setScreen(next < total ? "question" : "ready");
  }

  async function send(path: string, body: object): Promise<boolean> {
    setBusy(true);
    setError(null);
    const result = await post(path, { id, ...body }, locale);
    setBusy(false);
    if (result.ok) return true;
    if (result.code === "done") router.refresh(); // finished in another tab: show the result
    else setError(result.detail ?? common("error"));
    return false;
  }

  async function choose(question: TestQuestion, option: number) {
    if (!(await send("style-test/answer/", { question: question.id, option }))) return;
    const next = { ...answers, [question.id]: option };
    setAnswers(next);
    // On to the next question; after the last one, back to any that was skipped
    const skipped = questions.findIndex((q) => !(q.id in next));
    show(index + 1 < total ? index + 1 : skipped === -1 ? total : skipped);
  }

  async function finish() {
    if (await send("style-test/finish/", {})) {
      setBusy(true); // stays off until the result replaces this screen
      window.scrollTo(0, 0);
      router.refresh();
    }
  }

  if (!total) return null;

  if (screen === "start") {
    return (
      <section className="section">
        <div className="wrap narrow">
          <h1 className="h1">{t("title")}</h1>
          <p className="lead">{t("lead", { count: total })}</p>
          <p className="muted">{t("saved")}</p>
          <button type="button" className="btn" onClick={() => show(firstOpen === -1 ? total : firstOpen)}>
            {done === 0 ? t("start") : firstOpen === -1 ? t("toResult") : t("continue", { number: firstOpen + 1 })}
          </button>
        </div>
      </section>
    );
  }

  const question = screen === "question" ? questions[index] : null;
  const chosen = question ? answers[question.id] : undefined;
  return (
    <section className="section quiz">
      <div className="wrap narrow">
        <div className="quiz__top">
          <span>{question ? question.section : t("allAnswered")}</span>
          <span className="quiz__count">{t("progress", { number: question ? index + 1 : total, total })}</span>
        </div>
        <div className="quiz__line" aria-hidden="true">
          <span style={{ width: `${(done / total) * 100}%` }} />
        </div>

        <h1 className="quiz__title" ref={heading} tabIndex={-1}>
          {question ? question.text : t("readyTitle")}
        </h1>

        {question ? (
          <ul className="quiz__options">
            {question.options.map((option) => (
              <li key={option.id}>
                <button
                  type="button"
                  className="quiz__option"
                  aria-pressed={chosen === option.id}
                  disabled={busy}
                  onClick={() => choose(question, option.id)}
                >
                  {option.text}
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <>
            <p className="lead">{t("readyText")}</p>
            <button type="button" className="btn" disabled={busy} onClick={finish}>
              {t("showResult")}
            </button>
          </>
        )}
        <Errors messages={error ? [error] : undefined} />

        <div className="quiz__nav">
          <button
            type="button"
            className="btn btn--line btn--sm"
            disabled={busy}
            onClick={() => (index === 0 ? setScreen("start") : show(index - 1))}
          >
            {t("back")}
          </button>
          {question && chosen !== undefined ? (
            <button type="button" className="btn btn--line btn--sm" disabled={busy} onClick={() => show(index + 1)}>
              {t("next")}
            </button>
          ) : null}
        </div>
      </div>
    </section>
  );
}

/** Staff only: clears the preview so the test can be tried again. */
export function RestartPreview({ id }: { id: number }) {
  const t = useTranslations("styleTest");
  const locale = useLocale();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  return (
    <button
      type="button"
      className="btn btn--line btn--sm"
      disabled={busy}
      onClick={async () => {
        setBusy(true);
        await post("style-test/restart/", { id }, locale);
        setBusy(false);
        router.refresh();
      }}
    >
      {t("restart")}
    </button>
  );
}
