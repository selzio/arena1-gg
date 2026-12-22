# Verified FFA server statistics

On the VPS, stock Quake Live publishes ZeroMQ on loopback TCP:
`zmq_stats_enable 1`, `zmq_stats_ip 127.0.0.1`, `zmq_stats_port 28971`,
`zmq_stats_password` from the protected deployment secret. Never expose this port to the network: stock uses ZMQ PLAIN.
Match packets and player identities stay in the private SQLite database. Only FFA is collected
(including private unclassified matches); warmup player events are ignored. The public feed does
not expose GUIDs, Steam/Discord IDs, credentials, raw scores from outsiders, or unapproved matches.

Install pyzmq in a dedicated virtual environment, then run the matching release:
```
python live_stats.py --db /var/lib/arena1-stats/events.sqlite3 serve --password-file /path/to/private/stats-password
```
The service account must own the private database directory (0700). The checked-in systemd
unit passes the root-protected `/srv/arenaql/private/stats.secret` to the service via
`LoadCredential`; do not grant the bot access to the game's private directory.
Set `ARENA1_STATS_DB` in the existing bot environment to the database path; the bot must be able
to read it as its service user (keep both jobs under the same trusted service identity).
The private collector must be running before the match starts; PUB/SUB has no replay.
`python live_stats.py --db /var/lib/arena1-stats/events.sqlite3 recent` lists recent UUIDs,
map/times and packet counts for trusted operators without names or participant IDs.
The private database can grow during public play; monitor disk usage and agree retention before
enabling pruning. The unit does not transmit raw data or retain the ZMQ credential in SQLite.

Use the existing organizer result command. In its proof field, enter `stats:<MATCH_GUID>`
only after checking the source GUID privately. This augments that **confirmed** result; the
bot still controls placements, tie resolution, qualification and official results. Stats appear
only with a complete non-aborted FFA report, exact roster, configured map, slot, and 55-frag/15-minute rules.
Missing/ambiguous stats retain the organizer's result list with no inferred entries.
Ordinary proof text retains previous behavior. Public score is the engine SCORE
(not KILLS, which can differ after suicides); weapon accuracy is hits / shots when meaningful.
No automatic Elo calculation or public match leaderboard is introduced.

Install the site view with `python3 apply.py /path/to/tournaments/index.html` (rollback:
append `--rollback`). It also works on the Pages site copy; publish only reviewed integration.
Verify using fixtures or a fresh isolated match without modifying the public stage.
Runtime format references: https://github.com/MinoMino/minqlx/blob/master/python/minqlx/_zmq.py
and https://github.com/quakelive-server-standards/ql-stats-model (wire examples).

## Temporary feed continuity when shifting the bot first

Until the public website itself moves off Mac, `pull_feed.py` can copy the allowlisted
VPS public feed to the Mac gateway's existing file. Use a dedicated SSH public key under
`arena1feed` with `restrict,command="/usr/bin/cat -- <absolute public feed path>"`.
Pin the existing VPS host key; never use the deployment/root credential in launchd.
After confirming the VPS bot produces a fresh public feed and stopping the Mac bot,
run a single pull to the production file, then schedule it every 30 seconds.
Do not run two writers. Stale, oversized, invalid or older feeds do not replace the target.
The relay is not needed after website cutover. Remove only its LaunchAgent and dedicated
restricted key then; do not touch the shared Cloudflare Tunnel.
