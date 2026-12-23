#!/bin/bash
set -euo pipefail
umask 077
source_dir="$(cd "$(dirname "$0")" && pwd)"
release="$1"
[[ "$release" =~ ^[0-9a-f]{40}$ ]] || exit 1
home=/srv/arenaql/duel
private=/srv/arenaql/private
dest="/opt/arena1-duel/releases/$release"
[ ! -e "$dest" ] || exit 1
if ss -lunt | grep -Eq ':(27963|28963|28973)[[:space:]]'; then
  echo "Refusing to deploy: port occupied"; exit 1
fi
if systemctl is-active --quiet arena1-duel.service; then
  echo "Refusing initial deploy over running Duel service"; exit 1
fi
install -d -m 0750 -o arenaql -g arenaql "$home" "$home/baseq3" "$home/demos"
install -d -m 0755 /opt/arena1-duel/releases "$dest"
install -m 0755 "$source_dir/run.sh" "$dest/run.sh"
install -m 0644 "$source_dir/live_stats.py" "$source_dir/archive.py" "$source_dir/disk_guard.py" "$dest/"
install -m 0644 "$source_dir/server.cfg.in" "$source_dir/README.md" "$source_dir/arena1-workshop.txt" "$dest/"
install -m 0644 -o arenaql -g arenaql "$source_dir/arena1-workshop.txt" "$home/baseq3/arena1-workshop.txt"
python3 - "$source_dir/server.cfg.in" "$home" "$private" <<'PY'
import pathlib,sys,secrets,os,pwd
template,home,private=map(pathlib.Path,sys.argv[1:])
u=pwd.getpwnam('arenaql')
def get_secret(path):
    if not path.exists():
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:f.write(secrets.token_hex(32)+'\n')
    if path.is_symlink() or path.stat().st_mode&0o077:raise ValueError('insecure secret')
    return path.read_text().strip()
rcon=get_secret(private/'arena1-duel-rcon-password')
stats=get_secret(private/'arena1-duel-stats-password')
assert rcon!=stats
cfg=template.read_text().replace('__RCON__',rcon).replace('__STATS__',stats)
p=home/'baseq3/server.cfg'
if p.exists():raise ValueError('initial config already exists')
with p.open('x') as f:f.write(cfg)
os.chmod(p,0o600);os.chown(p,u.pw_uid,u.pw_gid)
# Only copy the existing access list for the same server owner; no new admins or bans.
src=pathlib.Path('/srv/arenaql/pilot/baseq3/access.txt')
dest=home/'baseq3/access.txt'
with dest.open('xb') as f:f.write(src.read_bytes())
os.chown(dest,u.pw_uid,u.pw_gid)
PY
ln -s "$dest" /opt/arena1-duel/current
for unit in "$source_dir"/arena1-duel*.service "$source_dir"/arena1-duel*.timer; do
  [ ! -e "/etc/systemd/system/$(basename "$unit")" ] || exit 1
  install -m 0644 "$unit" /etc/systemd/system/
done
systemctl daemon-reload
systemctl enable --now arena1-duel.service arena1-duel-stats.service arena1-duel-qlstats-proxy.service arena1-duel-demo-disk-guard.timer arena1-duel-demo-archive.timer
