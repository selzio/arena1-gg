# Homepage match scoreboard

A single three-column scoreboard replaces the table-like presentation. It keeps the original Russian/English definition list, values, stage order and mobile layout, with purely decorative players, crosshair and clock icons. Icons are inline CSS masks and introduce no image requests.

Deploy: `python3 apply.py <arena-static-root> <committed public directory>`. Add `--rollback` to remove the stylesheet link.

Removes the extra seeding sentence in both languages and the Russian no-JS fallback.
