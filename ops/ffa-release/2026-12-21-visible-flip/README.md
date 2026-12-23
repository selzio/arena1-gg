# ARENA1 visible flip motion

Clock digits update at the same wall-clock seconds as before. The two halves now visibly turn over 680 ms with a hinge shadow, using frame-by-frame transforms instead of relying on CSS animation start timings. Reduced motion and hidden tabs still update without motion.

Deploy with `python3 apply.py <arena-static-root>`; use `--rollback` to restore the earlier clock renderer.
