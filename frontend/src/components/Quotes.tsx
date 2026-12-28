import type { Quote } from "@/lib/types";

/** What clients say, in words. */
export function Quotes({ quotes }: { quotes: Quote[] }) {
  return (
    <div className="quotes">
      {quotes.map((quote) => (
        <figure className="quote-card" key={quote.id}>
          <blockquote>{quote.text}</blockquote>
          {quote.author ? <figcaption>{quote.author}</figcaption> : null}
        </figure>
      ))}
    </div>
  );
}
