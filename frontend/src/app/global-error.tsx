"use client";

import "@/styles/main.css";

// Shown when even the page frame can't be built, for example when the API is down.
export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <html lang="en">
      <body>
        <main className="section">
          <div className="wrap narrow">
            <h1 className="h1">Something went wrong</h1>
            <p>The page couldn&apos;t load. Try again in a moment.</p>
            <button type="button" className="btn" onClick={() => reset()}>
              Try again
            </button>
          </div>
        </main>
      </body>
    </html>
  );
}
