#!/bin/bash
# Exact existing native instance startup contract + the pinned Python plugin runtime.
set -eu
umask 077
release="$(dirname "$(readlink -f "$0")")"
case "${1:-}" in
 ffa) home=/srv/arenaql/pilot; port=27961; strict=();;
 duel) home=/srv/arenaql/duel; port=27963; strict=(+set net_strict 1);;
 *) echo "Unknown instance";exit 2;;
esac
pause="$home/.demo-recording-paused"
available_kib=$(df -Pk "$home" | awk 'NR==2 {print $4}')
case "$available_kib" in ''|*[!0-9]*) : > "$pause";; esac
record=1
if [ -e "$pause" ] || [ "${available_kib:-0}" -lt 8388608 ]; then
    : > "$pause"; record=0
fi
PYTHONHOME=/opt/arena1-elo/runtime-python312
export PYTHONHOME PYTHONNOUSERSITE=1 PYTHONPATH="$release/minqlxtended.zip"
export LD_LIBRARY_PATH="$PYTHONHOME/lib:/srv/arenaql/server/linux64"
cd /srv/arenaql/server
exec /usr/bin/stdbuf -oL -eL /usr/bin/env LD_PRELOAD="$release/minqlxtended.x64.so" /srv/arenaql/server/qzeroded.x64 +set fs_basepath /srv/arenaql/server +set fs_homepath "$home" +set net_ip 136.148.174.14 +set net_port "$port" "${strict[@]}" +set sv_serverType 2 +set sv_workshopFile arena1-workshop.txt +set sv_demoRecord "$record" +set qlx_plugins arena1_elo +set qlx_pluginsPath "$release/plugins" +set qlx_mapinfoScan 0 +set qlx_logLevel INFO
