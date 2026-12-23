#!/bin/sh
set -eu
if [ ! -x /srv/ql/qzeroded.x64 ]; then
  /opt/steamcmd/steamcmd.sh +force_install_dir /srv/ql +login anonymous +app_update 349090 validate +quit
fi
cd /srv/ql
test -x ./qzeroded.x64
data="$HOME/.quakelive/arena1"
mkdir -p "$data/baseq3/scripts"
cp /opt/arena1/arena1-pilot.factories "$data/baseq3/scripts/arena1-pilot.factories"
cp /opt/arena1/arena1-ffa.cfg "$data/baseq3/server.cfg"
printf 'set sv_serverType "%s"\n' "${QL_SERVER_TYPE:-1}" >> "$data/baseq3/server.cfg"
printf "%s\n" "almostlost|arena1ffa" > "$data/baseq3/arena1-mappool.txt"
export LD_LIBRARY_PATH="/srv/ql/linux64${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
mkdir -p "$HOME/.steam/sdk64"
if [ -f /srv/ql/linux64/steamclient.so ]; then
  ln -sf /srv/ql/linux64/steamclient.so "$HOME/.steam/sdk64/steamclient.so"
fi
case "${QL_BIND_IP:-127.0.0.1}:${QL_SERVER_TYPE:-1}" in
  127.0.0.1:0|127.0.0.1:1) ;;
  *)
    if [ -z "${QL_PASSWORD:-}" ]; then
      echo "Set QL_PASSWORD in .env.local before enabling non-local access" >&2
      exit 1
    fi
    ;;
esac
set --
if [ -n "${QL_PASSWORD:-}" ]; then set -- +set g_password "$QL_PASSWORD"; fi
exec ./qzeroded.x64 +set fs_basepath /srv/ql +set fs_homepath "$data" +set net_ip 0.0.0.0 +set net_port 27960 +set sv_serverType "${QL_SERVER_TYPE:-1}" "$@"
