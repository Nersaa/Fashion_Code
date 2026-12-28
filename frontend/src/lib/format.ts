const CURRENCY_SIGNS: Record<string, string> = { EUR: "€", USD: "$", PLN: "zł", UAH: "₴", GBP: "£" };

/** "29.00" -> "29 €". "29.50" -> "29.50 €" in English, "29,50 €" in Russian and Ukrainian. */
export function money(value: string | number | null | undefined, currency = "EUR", locale = "en"): string {
  if (value === null || value === undefined || value === "") return "";
  const number = Number(value);
  let amount = Number.isInteger(number) ? String(number) : number.toFixed(2);
  if (!locale.startsWith("en")) amount = amount.replace(".", ",");
  return `${amount} ${CURRENCY_SIGNS[currency] ?? currency}`;
}

/** "2026-12-04" -> "4 December 2026" / "4 декабря 2026" / "4 грудня 2026". */
export function longDate(value: string, locale: string): string {
  const date = new Date(value.length === 10 ? `${value}T12:00:00` : value);
  const parts = new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", year: "numeric" }).formatToParts(date);
  const part = (type: Intl.DateTimeFormatPartTypes) => parts.find((p) => p.type === type)?.value ?? "";
  return `${part("day")} ${part("month")} ${part("year")}`;
}

/** "FASHION CODE" stays one line; a name with an ampersand takes two: "Cut & Cloth" -> ["Cut &", "Cloth"]. */
export function brandLines(name: string): string[] {
  const at = name.indexOf(" & ");
  return at === -1 ? [name] : [`${name.slice(0, at)} &`, name.slice(at + 3)];
}

/** "FASHION CODE" -> "FC", "Cut & Cloth" -> "C&C". */
export function monogram(name: string): string {
  const lines = brandLines(name);
  if (lines.length === 2 && lines[0] && lines[1]) return `${lines[0][0]}&${lines[1][0]}`;
  return name
    .split(/\s+/)
    .filter((word) => /^\p{L}/u.test(word))
    .slice(0, 2)
    .map((word) => word[0])
    .join("")
    .toUpperCase();
}
