# ARENA1 mobile masthead spacing

Reserve the taller fixed masthead plus a gap on mobile. Remove the optional effects control from Home and Tournaments, retaining the OS reduced-motion preference and live countdown. Desktop spacing and swipe navigation are unchanged.

Deploy with `python3 apply.py <arena-static-root> <viewer-index.html>`; append `--rollback` to restore the previous mobile CSS and optional effects switch.
