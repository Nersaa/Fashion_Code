"use client";

import type { FieldErrors } from "@/lib/client";

export function Errors({ messages }: { messages?: string[] }) {
  if (!messages?.length) return null;
  return (
    <>
      {messages.map((message) => (
        <p className="error" key={message} role="alert">
          {message}
        </p>
      ))}
    </>
  );
}

/** Errors that belong to the whole form: wrong password, payment provider down and so on. */
export function FormErrors({ errors, detail }: { errors: FieldErrors; detail?: string }) {
  return <Errors messages={[...(errors.__all__ ?? []), ...(detail ? [detail] : [])]} />;
}

type FieldProps = {
  name: string;
  label: string;
  type?: "email" | "password" | "text";
  autoComplete?: string;
  errors?: string[];
  help?: React.ReactNode;
  autoFocus?: boolean;
};

export function Field({ name, label, type = "text", autoComplete, errors, help, autoFocus }: FieldProps) {
  const id = `id_${name}`;
  const describedBy = help ? `${id}_help` : undefined;
  return (
    <div className={`field${errors?.length ? " has-error" : ""}`}>
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        name={name}
        type={type}
        autoComplete={autoComplete}
        required
        autoFocus={autoFocus}
        aria-invalid={errors?.length ? true : undefined}
        aria-describedby={describedBy}
      />
      {help ? (
        <div className="help" id={describedBy}>
          {help}
        </div>
      ) : null}
      <Errors messages={errors} />
    </div>
  );
}

export function CheckField({ name, label, errors }: { name: string; label: React.ReactNode; errors?: string[] }) {
  return (
    <div className={`field field--check${errors?.length ? " has-error" : ""}`}>
      <label>
        <input type="checkbox" name={name} aria-invalid={errors?.length ? true : undefined} /> <span>{label}</span>
      </label>
      <Errors messages={errors} />
    </div>
  );
}

/** The form's values as a plain object; checkboxes become true/false. */
export function formValues(form: HTMLFormElement): Record<string, string | boolean> {
  const values: Record<string, string | boolean> = {};
  for (const element of Array.from(form.elements)) {
    if (!(element instanceof HTMLInputElement) || !element.name) continue;
    if (element.type === "radio") {
      if (element.checked) values[element.name] = element.value;
      continue;
    }
    values[element.name] = element.type === "checkbox" ? element.checked : element.value;
  }
  return values;
}
