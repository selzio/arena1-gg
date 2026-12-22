#!/bin/sh
# Only the main public FFA instance. Never delete demo files or resume after a disk pause.
set -eu
umask 077
home=/srv/arenaql/pilot
pause="$home/.demo-recording-paused"
available_kib=$(df -Pk "$home" | awk 'NR==2 {print $4}')
case "$available_kib" in ''|*[!0-9]*) echo "Cannot determine free disk space; demos disabled" >&2; : > "$pause";; esac
record=1
if [ -e "$pause" ] || [ "${available_kib:-0}" -lt 8388608 ]; then
    : > "$pause"
    record=0
    echo "ARENA1 demos paused: disk safety marker set; manual resume only" >&2
fi
exec /usr/bin/stdbuf -oL -eL /usr/bin/env LD_PRELOAD=/usr/local/lib/arena1/minqlxtended_nopy.so /srv/arenaql/server/run_server_x64.sh +set fs_homepath "$home" +set net_ip 136.148.174.14 +set net_port 27961 +set sv_serverType 2 +set sv_demoRecord "$record"
