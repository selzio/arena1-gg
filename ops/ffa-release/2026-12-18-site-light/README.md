# ARENA1: site-wide lighting

The shared light sheet is loaded by all eight shells, including tools and the separately served demo viewer. Run `apply.py <arena-static-root> <viewer-index.html> <committed-css-file>` in the runtime environment. This changes only stylesheet references; it does not copy private data or alter the applications. The two championship shells are recorded here; tool shells are patched in place to preserve their own bundles. For rollback, remove the new link from tool shells and restore the previous link on the championship shells.
