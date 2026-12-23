# ARENA1 tool update

Trainer uses the dedicated bundle built with esbuild from `src/entries/trainer.tsx` (ESM, ES2020, production React). Deploy it as `/assets/trainer-practice-v1.js`, then use the supplied trainer shell. Existing item icons are served from `/respawn-lab/icons/`.

Deploy the two `arena-tool-footer-v1` assets and load them in the main tool SPA shell, Demo Viewer (including the separate app shell), Respawn Lab (both routes), and the Timing Trainer. The homepage and tournament page already have an equivalent footer and should not load this one.
