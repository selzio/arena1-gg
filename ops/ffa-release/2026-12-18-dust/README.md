# ARENA1: dust in the light

Two sparse, slow layers of dust are masked to the existing warm spill under the masthead. They scroll away with the wall light, never receive clicks, and stop moving with the reduced-motion preference. The original ambient lighting and footer are unchanged.

Deploy after committing the release. Pass the static root, standalone viewer index, and the committed `public/assets/arena1-unified/arena-site-light-v2.css` to `python3 apply.py`. Add `--rollback` to restore the v1 references without altering other shell changes.
