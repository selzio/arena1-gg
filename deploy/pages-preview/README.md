# ARENA1 Cloudflare Pages preview

Static snapshot of the public Mac origin at production website commit `a3d9227`.
Pages project root: `deploy/pages-preview`; build command: none; build output directory: `site`.
The Mac origin's `ffa-home.html` is now `site/index.html`. Pages handles clean HTML paths.
Preview is non-indexed and marked on-page. Do not assign a custom domain yet.

The preview schedule is entirely synthetic. It runs on the small Pages Function in
`functions/tournaments/data.json.js` so the browser can verify countdown and stage navigation
without hitting Mac or exposing the real database. The /demo-viewer/ destination is marked
as not connected. The existing /skill/demos frontend can render, but its embedded backend is
intentionally not connected. Do not promote this fixture or placeholder to production.

Before switching arena1.gg:
1. Confirm a VPS deliberately assigned to ARENA1, with separate private data and service users.
2. Back up main SQLite, shared profiles, and the stage-specific SQLite databases with SQLite's
   online backup API; test consistency and restore privately. Do not start another production bot.
3. Validate demo map and player preparation end-to-end and a fresh, sanitized tournament feed from
   VPS. Bind VPS backend paths on the Pages origin before production.
4. Run staging checks, validate DNS rollback and only then perform the short single-bot cutover.
