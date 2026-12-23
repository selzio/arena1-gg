# Spray-painted match stats

Hand-cut stencil numerals, paint grain and soft overspray through inline vector masks. The original match values and accessible labels remain text. No new assets are fetched except the versioned CSS.

From repo root, re-create the masks with python3 ops/ffa-release/2026-12-18-match-spray/generate.py.

Deploy: python3 apply.py <arena-static-root> <committed public directory>. Pass --rollback to restore v2.
