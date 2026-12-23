#!/bin/sh
set -eu
umask 077
home=/srv/arenaql/duel
pause="$home/.demo-recording-paused"
available_kib=$(df -Pk "$home" | awk 'NR==2 {print $4}')
case "$available_kib" in ''|*[!0-9]*) : > "$pause";; esac
record=1
if [ -e "$pause" ] || [ "${available_kib:-0}" -lt 8388608 ]; then
    : > "$pause"; record=0
fi
exec /usr/bin/stdbuf -oL -eL /usr/bin/env LD_PRELOAD=/usr/local/lib/arena1/minqlxtended_banner_nopy_verified.so /srv/arenaql/server/run_server_x64.sh +set fs_homepath "$home" +set net_ip 136.148.174.14 +set net_port 27963 +set net_strict 1 +set sv_serverType 2 +set sv_workshopFile arena1-workshop.txt +set sv_demoRecord "$record"
