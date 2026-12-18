# ARENA1 mobile navigation

The shared masthead uses a collapsible navigation at 700 CSS px and below on all eight shells. The logo and RU/EN switches stay visible. The selected section is marked, link selection closes the menu, and Escape or an outside tap dismisses it. Desktop navigation is unchanged.

Deploy this committed directory with `python3 apply.py <arena-static-root> <viewer-index.html>`. Use the same command with `--rollback` to restore the previous masthead references without touching the rest of a shell or removing cached assets.
