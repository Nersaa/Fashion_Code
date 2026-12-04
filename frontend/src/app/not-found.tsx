import "@/styles/main.css";

import Link from "next/link";

// Addresses outside the language folders (/en/, /ru/, /uk/) end up here.
export default function GlobalNotFound() {
  return (
    <html lang="en">
      <body>
        <main className="section">
          <div className="wrap narrow">
            <h1 className="h1">Page not found</h1>
            <p>This page doesn&apos;t exist or has moved.</p>
            <Link className="btn" href="/">
              Back to the home page
            </Link>
          </div>
        </main>
      </body>
    </html>
  );
}
