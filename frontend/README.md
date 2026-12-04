# Style & Identity Lab: the site

The public site, built with Next.js 16 and TypeScript. The data, the admin and payments are in the
Django project one level up; see the main [README](../README.md) for the whole picture.

```powershell
npm install
npm run dev        # http://localhost:3000, Django must be running on :8000
npm run lint
npx tsc --noEmit
npm run build
```

`DJANGO_URL` (default `http://127.0.0.1:8000`) tells the site where Django answers. It is used for
reading data on the server and for passing `/api/`, `/admin/`, `/media/` and the other Django paths
through. For a build, set it before `npm run build`: the pass-through rules are fixed at build time.

## Where things are

| | |
|---|---|
| `src/app/[locale]/` | pages; the folder names are the addresses (`looks/[slug]` is `/en/looks/<slug>/`) |
| `src/components/` | header, footer, look card, plans, services table, forms |
| `src/lib/api.ts` | reading from the Django API on the server, with the visitor's cookies and language |
| `src/lib/client.ts` | sending forms from the browser, with the CSRF token |
| `src/lib/types.ts` | the shapes of the API answers |
| `src/i18n/`, `src/proxy.ts` | languages in the address and the switcher (next-intl) |
| `messages/` | site texts in English, Russian and Ukrainian |
| `src/styles/main.css` | the whole design |
