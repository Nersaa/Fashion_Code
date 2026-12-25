import "@/styles/main.css";

import Link from "next/link";

// Addresses outside the language folders (/en/, /ru/, /uk/) end up here, so the language is unknown.
export default function GlobalNotFound() {
  return (
    <html lang="uk">
      <body>
        <main className="section">
          <div className="wrap narrow">
            <h1 className="h1">Сторінку не знайдено</h1>
            <p>Такої сторінки немає або її перенесено.</p>
            <p lang="en">This page doesn&apos;t exist or has moved.</p>
            <Link className="btn" href="/">
              На головну
            </Link>
          </div>
        </main>
      </body>
    </html>
  );
}
