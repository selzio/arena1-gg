# ARENA1 FFA homepage

`index.html` is a standalone, Russian-language landing page for the closed pilot. It does not open registration, publish a match date, collect personal data, or include server credentials. When registration is agreed, replace the status and add the verified signup and Discord steps.

For the current Mac gateway, copy `index.html` as `ffa-home.html` inside the configured Arena1 public root. Generate a staged gateway with `python3 stage-gateway.py CURRENT_GATEWAY STAGED_GATEWAY`, check the exact diff and run `node --check STAGED_GATEWAY`. Back up the gateway, atomically install the checked copy, and reload its LaunchAgent. Only the Arena1 exact root changes; the previous index and SPA fallback, demo-viewer proxy, DNS and other hosts stay unchanged. If the new file is absent, the gateway falls back to the previous index. To roll back the landing page immediately, move the new file out of the public root. Restore the gateway backup and reload if its changes need to be reverted as well.

Check the production root and the linked demo viewer, Respawn Lab, and Timing Trainer. For a future independent static deployment, place this file at its exact root without removing those routes or their backends.
