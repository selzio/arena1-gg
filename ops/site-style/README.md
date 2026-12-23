# Shared classic shell for arena1.gg

The original FFA landing keeps the Almost Lost levelshot. The shared outer menu
and palette match its classic dark/light theme. The four navigation links work
across full page loads, including when returning from a standalone tool.

Publish `public/assets/arena1-unified` at the same path on the ARENA1 origin.
Run `python3 ops/site-style/attach-shell.py MODE INPUT OUTPUT` on each published
HTML document, after its own build, before installing it. Use a staged output
and an atomic replacement; back up the installed documents before changing any.

| Pages | Mode |
| --- | --- |
| FFA landing, site fallback, /skill/demos, /skill/respawn-lab, /skill/trainer | react |
| /demo-viewer/ gateway upstream public/index.html | viewer |
| /respawn-lab/ standalone index.html | lab |

The enhancement is same-origin and uses no external dependencies. It installs
only a single visible header at top level; embedded player and lab do not receive
a duplicate menu. React views keep their existing language/theme controls as a
state bridge. The menu preference persists across pages. Standalone tools retain
their existing content language and internal controls. Restore the backed-up
HTML files to roll back without changing servers, routes, or application code.
