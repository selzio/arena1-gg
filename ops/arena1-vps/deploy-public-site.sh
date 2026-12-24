#!/bin/bash
set -euo pipefail
umask 022
exec 9>/run/lock/arena1-site-deploy.lock
flock -n 9 || exit 0
repo=https://github.com/selzio/arena1-gg.git
branch=refs/heads/deploy/arena1-vps-production
state=/srv/arena1/deploy
base=/srv/arena1/releases
cfg=/etc/nginx/sites-available/arena1
sha=$(git ls-remote --exit-code "$repo" "$branch" | awk '{print $1}')
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || exit 1
old=$(sed -nE 's@^[[:space:]]*root /srv/arena1/releases/([a-f0-9]{40});@\1@p' "$cfg")
[[ "$old" =~ ^[0-9a-f]{40}$ ]] || exit 1
[[ "$sha" != "$old" ]] || exit 0
# Only release the exact branch head when its designated GitHub Actions validation passed.
python3 - "$sha" <<'PY'
import json,sys,urllib.request
sha=sys.argv[1]
url="https://api.github.com/repos/selzio/arena1-gg/actions/workflows/arena1-vps-production.yml/runs?branch=deploy%2Farena1-vps-production&head_sha="+sha+"&status=success&per_page=5"
req=urllib.request.Request(url,headers={"User-Agent":"ARENA1-release-check","Accept":"application/vnd.github+json"})
with urllib.request.urlopen(req,timeout=15) as r: data=json.load(r)
if not any(run.get("head_sha")==sha and run.get("head_branch")=="deploy/arena1-vps-production" and run.get("conclusion")=="success" for run in data.get("workflow_runs",[])):
 raise SystemExit("Validation not complete for this commit")
PY
new="$base/$sha"
if [[ ! -d "$new" ]]; then
 stage=$(mktemp -d "$base/.release.XXXXXXXX")
 trap 'rm -rf -- "$stage"' EXIT
 git -C "$stage" init -q
 git -C "$stage" fetch -q --depth=1 "$repo" "$branch"
 [[ "$(git -C "$stage" rev-parse FETCH_HEAD)" == "$sha" ]]
 git -C "$stage" ls-tree -r "$sha" deploy/pages-preview/site | awk '$1 != "100644" && $1 != "100755" {exit 1}'
 mkdir "$stage/site"
 git -C "$stage" archive "$sha" deploy/pages-preview/site | tar -xf - -C "$stage/site" --strip-components=3
 cd "$stage/site"
 test -s index.html
 test -s tournaments/index.html
 test -s respawn-lab/index.html
 test -s assets/ffa-home/main-ffa-landing-v4.js
 test ! -e tournaments/data.json
 test ! -e demo-viewer/index.html
 test ! -e _headers
 test -z "$(find . -type l -print -quit)"
 test -z "$(find . \( -name '.env*' -o -name '*.sqlite*' -o -name '*.key' -o -name '*.pem' -o -name '.git' \) -print -quit)"
 ! grep -q 'arena1-preview-badge' index.html
 grep -q 'matchStats' tournaments/index.html
 cd /
 find "$stage/site" -type d -exec chmod 755 {} +
 find "$stage/site" -type f -exec chmod 644 {} +
 printf '%s\n' "$sha" > "$stage/site/.release-sha"
 mv "$stage/site" "$new"
fi
test -s "$new/index.html"
test "$(cat "$new/.release-sha")" = "$sha"
backup="$state/nginx-previous-$old.conf"
cp -a "$cfg" "$backup"
python3 - "$cfg" "$old" "$sha" <<'PY'
import sys,pathlib
p=pathlib.Path(sys.argv[1]); old,new=sys.argv[2:]
s=p.read_text(); assert s.count("/srv/arena1/releases/"+old)==1
assert s.count('X-ARENA1-Release "'+old+'"')==1
p.write_text(s.replace("/srv/arena1/releases/"+old,"/srv/arena1/releases/"+new).replace('X-ARENA1-Release "'+old+'"','X-ARENA1-Release "'+new+'"'))
PY
verify_tools_policy() {
 if grep -q 'ARENA1_TOOLS_CLOSED=1' "$cfg"; then
   for path in /skill/demos/ /skill/respawn-lab/ /skill/trainer/ /demo-viewer/ /demo-viewer/api/manifest /respawn-lab/; do
     [[ "$(curl -sS --max-time 5 -H 'Host: arena1.gg' -o /dev/null -w '%{http_code}' "http://127.0.0.1:8080$path")" == 404 ]] || return 1
   done
 else
   curl -fsS -H 'Host: arena1.gg' -o /dev/null http://127.0.0.1:8080/demo-viewer/
 fi
}
if nginx -t && systemctl reload nginx; then
 for i in {1..10}; do
   if curl -fsSI --max-time 5 -H 'Host: arena1.gg' http://127.0.0.1:8080/ | grep -iq "X-ARENA1-Release: $sha" &&
      cmp -s "$new/index.html" <(curl -fsS -H 'Host: arena1.gg' http://127.0.0.1:8080/) &&
      curl -fsS -H 'Host: arena1.gg' -o /dev/null http://127.0.0.1:8080/tournaments/data.json &&
      verify_tools_policy; then
     printf '%s\n' "$sha" > "$state/current-sha"
     echo "Deployed approved GitHub Actions release $sha"
     exit 0
   fi
   sleep 1
 done
fi
cp -a "$backup" "$cfg"
nginx -t && systemctl reload nginx
echo "Release verification failed; restored $old" >&2
exit 1
