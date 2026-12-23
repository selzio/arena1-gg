# ARENA1: fixed masthead light

The warm light follows the fixed masthead, with dust at the same viewport offset. Scrolling no longer carries the illumination away. Dust and warm light share the same gentle flicker. The wall, cool ambient lighting and violet footer remain page-bound.

Deploy using `python3 apply.py <arena-static-root> <viewer-index.html> <committed arena-site-light-v4.css>`. Add `--rollback` to restore version 3 without changing other shell edits.
