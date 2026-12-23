# ARENA1 mobile swipe navigation

At 700 CSS px and below, the fixed masthead has a full-width, single-line horizontal scroller below the brand and language controls. The active section is brought into view on initial load, on language changes and when resizing. Desktop navigation and reduced-motion override are preserved.

Deploy: `python3 apply.py <arena-static-root> <viewer-index.html>`. Roll back with the same command and `--rollback`. The update swaps only two shared asset references in each of the eight shells; no bot or gateway restart is required.
