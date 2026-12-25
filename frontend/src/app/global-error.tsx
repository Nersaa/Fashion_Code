"use client";

import "@/styles/main.css";

// Shown when even the page frame can't be built, for example when the API is down.
export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <html lang="uk">
      <body>
        <main className="section">
          <div className="wrap narrow">
            <h1 className="h1">Щось пішло не так</h1>
            <p>Сторінка не завантажилася. Спробуйте за хвилину.</p>
            <p lang="en">The page couldn&apos;t load. Try again in a moment.</p>
            <button type="button" className="btn" onClick={() => reset()}>
              Спробувати знову
            </button>
          </div>
        </main>
      </body>
    </html>
  );
}
