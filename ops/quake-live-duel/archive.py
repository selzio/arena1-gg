#!/usr/bin/env python3
"""Archive *only* played-match POVs; never discard original sessions until explicitly validated."""
import argparse, collections, datetime as dt, hashlib, json, os, pathlib as P, pwd
import re, shutil, sqlite3, stat, struct, subprocess, tempfile
UUID=re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
MAP=re.compile(r"^[a-z0-9_-]{1,80}$")
CMD=re.compile(r'^cs\s+(\d+)\s+"(.*)"\s*$',re.S)
MIN_FREE=8*1024**3
def safe_json(path, data):
    fd,name=tempfile.mkstemp(dir=path.parent,prefix=".meta-")
    try:
        with os.fdopen(fd,"w") as f: json.dump(data,f,ensure_ascii=False,sort_keys=True,indent=2); f.flush(); os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)
def fingerprint(path):
    s=path.lstat()
    if not stat.S_ISREG(s.st_mode) or path.is_symlink(): raise ValueError("not ordinary file")
    return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns]
def file_sha(path):
    with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def validate_framing(path):
    sz=path.stat().st_size
    with path.open("rb") as f:
        count=0
        while True:
            hdr=f.read(8)
            if len(hdr)!=8: raise ValueError("no complete demo terminator")
            seq,n=struct.unpack("<ii",hdr)
            if (seq,n)==(-1,-1):
                if not count or f.tell()!=sz: raise ValueError("bad terminal frame")
                return count
            if n<=0 or n>1024*1024 or f.tell()+n>sz: raise ValueError("invalid demo frame length")
            f.seek(n,1);count+=1
def invoke(args):
    u=pwd.getpwnam("arenaql")
    r=subprocess.run([str(a) for a in args],capture_output=True,timeout=90,
                      user=u.pw_uid,group=u.pw_gid,extra_groups=[],check=False)
    if r.returncode: raise ValueError("parser or cutter failed: code "+str(r.returncode))
    return r.stdout
def frame_offsets(path,cutter):
    rows=collections.defaultdict(list)
    for row in invoke([cutter,"--frames",path]).decode("ascii").splitlines():
        idx,ms,offset=map(int,row.split())
        rows[idx].append((ms,offset))
    if not rows: raise ValueError("no decoded snapshots")
    return dict(rows)
def prefix_to(path,tmp,offset):
    with path.open("rb") as source,tmp.open("xb") as output:
        left=offset
        while left:
            chunk=source.read(min(left,1024*1024))
            if not chunk:raise ValueError("incomplete source prefix")
            output.write(chunk);left-=len(chunk)
        output.write(struct.pack("<ii",-1,-1))
        output.flush();os.fsync(output.fileno())
def info(path,parser):
    return json.loads(invoke([parser,"-q","-c","-a=gcr",path]))
def frames(path,cutter):
    rows=collections.defaultdict(list)
    for row in invoke([cutter,"--frames",path]).decode("ascii").splitlines():
        idx,ms,*offset=map(int,row.split()); rows[idx].append(ms)
    if not rows: raise ValueError("no decoded snapshots")
    return dict(rows)
def parse_map(cs):
    a=cs.split("\\")
    if a[0]=="": a=a[1:]
    return dict(zip(a[::2],a[1::2])).get("mapname","").lower()
def records(d):
    # Raw config strings are initial gamestate. Raw commands carry subsequent updates.
    out=[]
    for idx,g in enumerate(d.get("gameStates",[])):
        initial={x["index"]:x["rawString"] for x in d.get("rawConfigStrings",[]) if x["gameStateNumber"]==idx+1}
        commands=[]
        for x in d.get("rawCommands",[]):
            if x["gameStateNumber"]!=idx+1:continue
            m=CMD.match(x["rawCommand"])
            if m: commands.append((x["serverTime"],int(m[1]),m[2]))
        seq=[(g["startTime"],initial.get(712,""))]
        seq.extend((t,value) for t,k,value in commands if k==712)
        out.append({"idx":idx,"map":parse_map(initial.get(0,"")),"start":g["startTime"],"end":g["endTime"],"guids":seq,
                    "match_intervals":[[m["startTime"],m["endTime"]] for m in g["matches"]],
                    "live_starts":[t for t,k,v in commands if k==5 and v==r"\time\0" and any(t2==t and k2==13 and v2==str(t) for t2,k2,v2 in commands)],
                    "ends":[t for t,k,v in commands if (k==14 and v=="1") or (k==5 and v==r"\time\-1")]})
    return out
def stable_guid(s,a,b):
    current=""
    for t,guid in s["guids"]:
        if t<=a: current=guid
        elif t<=b and guid!=current: return ""
    return current if UUID.fullmatch(current) else ""
def load_matches(db):
    con=sqlite3.connect(db.as_uri()+"?mode=ro",uri=True,timeout=5)
    try:
        rows=con.execute("SELECT guid,started,map,end_at,aborted,report_conflict FROM matches WHERE end_at IS NOT NULL").fetchall()
        out={}
        for guid,started,map_,end,aborted,conflict in rows:
            if conflict or not UUID.fullmatch(guid) or not MAP.fullmatch(map_) or end<started:continue
            reports=con.execute("SELECT raw FROM events WHERE guid=? AND kind='MATCH_REPORT'",(guid,)).fetchall()
            if not reports:continue
            lengths={json.loads(r[0])["DATA"]["GAME_LENGTH"] for r in reports}
            if len(lengths)!=1:continue
            n=lengths.pop()
            if type(n) is not int or n<0:continue
            out[guid]={"utc_start":started,"utc_end":end,"map":map_,"duration_sec":n,"aborted":bool(aborted)}
        return out
    finally:con.close()
def authorities(cache, matches):
    candidates=collections.defaultdict(set)
    for item in cache.values():
        for s in item["states"]:
            for a,b in s["match_intervals"]:
                guid=stable_guid(s,a,b); m=matches.get(guid)
                if (m and s["map"]==m["map"] and a in s["live_starts"] and b in s["ends"]
                    and b>a and abs((b-a)/1000-m["duration_sec"])<=2):
                    candidates[guid].add((a,b))
    # Conflicts must never be guessed from wall-clock filename.
    return {g:next(iter(v)) for g,v in candidates.items() if len(v)==1}
def archive_name(p,sha,idx):
    # Retain source user-visible name; use digest to disambiguate, not player ID.
    stem=p.stem[:125]
    return f"{stem}_{sha[:12]}_gs{idx+1}.dm_91"
def cut_verified(src,tmp,parser,cutter,s,a,b,guid,expected):
    # Preceding snapshot provides decoder state, but output must retain only
    # actual in-match snapshots. Try bounded variants; compare every timestamp.
    source_offsets=frame_offsets(src,cutter)
    all_frames=[t for t,_ in source_offsets[s["idx"]]]
    def valid_output():
        validate_framing(tmp)
        got=frames(tmp,cutter)
        if got!={0:expected}:return False
        st=records(info(tmp,parser))
        return (len(st)==1 and st[0]["start"]==expected[0] and st[0]["end"]==expected[-1]
                and st[0]["map"]==s["map"] and stable_guid(st[0],expected[0],expected[-1])==guid)
    # A late join may begin with an already-live gamestate. Preserve its original
    # packet stream up to the last match snapshot instead of synthesizing a new start.
    if s["idx"]==0 and len(source_offsets)==1 and all_frames[:len(expected)]==expected:
        try:
            offset=source_offsets[0][len(expected)-1][1]
            prefix_to(src,tmp,offset)
            # The cutter subprocess runs as arenaql; root-created prefix must be readable.
            u=pwd.getpwnam("arenaql"); os.chown(tmp,u.pw_uid,u.pw_gid);os.chmod(tmp,0o640)
            if valid_output():return
        except (OSError,ValueError,KeyError,subprocess.TimeoutExpired):pass
    prev=max((t for t in all_frames if t<expected[0]),default=expected[0]-1)
    for seed in dict.fromkeys([prev,max(0,expected[0]-1),max(0,expected[0]-25),a]):
        if tmp.exists():tmp.unlink()
        try:
            invoke([cutter,src,tmp,s["idx"],seed,b])
            if valid_output():return
        except (OSError,ValueError,KeyError,subprocess.TimeoutExpired):continue
    raise ValueError("cut did not reconstruct every in-match snapshot")
def process(args):
    src=P.Path(args.source); dest=P.Path(args.output); state=P.Path(args.state)
    dest.mkdir(parents=True,exist_ok=True,mode=0o750)
    state.mkdir(parents=True,exist_ok=True,mode=0o700)
    gid=pwd.getpwnam("arenaql").pw_gid
    os.chown(dest,0,gid);os.chmod(dest,0o750)
    cache_path=state/"sessions.json"; cache=json.loads(cache_path.read_text()) if cache_path.exists() else {}
    paths={}
    for p in sorted(src.glob("*.dm_91")):
        try:
            sig=fingerprint(p)
            if sig[2]<16:continue
            key=p.name
            if key not in cache or cache[key]["fingerprint"]!=sig:
                validate_framing(p);meta=records(info(p,args.parser));sha=file_sha(p)
                if fingerprint(p)!=sig:continue
                cache[key]={"fingerprint":sig,"sha256":sha,"states":meta}
            paths[key]=p
        except (OSError,ValueError,KeyError,subprocess.TimeoutExpired) as e:
            print("WARNING: finalized source held unmodified; scan failed:",type(e).__name__,flush=True)
    safe_json(cache_path,cache)
    matches=load_matches(P.Path(args.db))
    auth=authorities(cache,matches)
    success=0; pending=0
    for name,p in paths.items():
        item=cache[name]
        for s in item["states"]:
            for guid,(a,b) in auth.items():
                if s["map"]!=matches[guid]["map"]:continue
                lo=max(a,s["start"]);hi=min(b,s["end"])
                if hi<=lo or stable_guid(s,lo,hi)!=guid:continue
                # Match folder from exact collector match GUID + UTC start, not source filename.
                m=matches[guid];date=dt.datetime.fromtimestamp(m["utc_start"],dt.timezone.utc).strftime("%Y%m%d-%H%M%SZ")
                folder=dest/f'{date}_{m["map"]}_{guid}';folder.mkdir(exist_ok=True,mode=0o750);os.chown(folder,0,gid);os.chmod(folder,0o750)
                out=folder/archive_name(p,item["sha256"],s["idx"])
                manifest=folder/"match.json"; data=json.loads(manifest.read_text()) if manifest.exists() else {"guid":guid,"map":m["map"],"UTC_start":date,"UTC_end":dt.datetime.fromtimestamp(m["utc_end"],dt.timezone.utc).isoformat(),"match_start_ms":a,"match_end_ms":b,"povs":{}}
                current=data["povs"].get(out.name)
                if out.exists():
                    if current and current["source_sha256"]==item["sha256"] and file_sha(out)==current["output_sha256"]:continue
                    print("WARNING: output exists without matching manifest; no overwrite",flush=True);pending+=1;continue
                if shutil.disk_usage(src).free<MIN_FREE:
                    print("WARNING: disk below 8 GiB; archive postponed",flush=True);pending+=1;continue
                u=pwd.getpwnam("arenaql")
                work=P.Path(tempfile.mkdtemp(dir=folder,prefix=".cut-"))
                os.chown(work,u.pw_uid,u.pw_gid);os.chmod(work,0o700)
                # Folder chain must be traversable for the unprivileged isolated cutter.
                tmp=work/"match.dm_91"
                try:
                    fr=frames(p,args.cutter).get(s["idx"],[])
                    expected=[t for t in fr if lo<=t<=hi]
                    if not expected:raise ValueError("no overlap snapshots")
                    cut_verified(p,tmp,args.parser,args.cutter,s,lo,hi,guid,expected)
                    if fingerprint(p)!=item["fingerprint"]:raise ValueError("source changed")
                    entry={"source":name,"source_sha256":item["sha256"],"output_sha256":file_sha(tmp),"game_state":s["idx"]+1,"actual_start_ms":expected[0],"actual_end_ms":expected[-1],"snapshots":len(expected),"partial":expected[0]>a or expected[-1]<b,"original_retained":True}
                    os.chmod(tmp,0o640)
                    # Hardlink publishing from private temp on same filesystem is atomic & refuses overwrite.
                    os.link(tmp,out)
                    data["povs"][out.name]=entry
                    safe_json(manifest,data)
                    success+=1
                except (OSError,ValueError,KeyError,subprocess.TimeoutExpired) as e:
                    print("WARNING: session retained, match conversion not verified:",type(e).__name__,flush=True);pending+=1
                finally:
                    shutil.rmtree(work)
    print(json.dumps({"authoritative_matches":len(auth),"new_verified_povs":success,"pending":pending,"sessions_examined":len(paths),"raw_sources_retained":True}),flush=True)
if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--source",default="/srv/arenaql/duel/demos")
    ap.add_argument("--output",default="/srv/arenaql/duel/demos/matches")
    ap.add_argument("--state",default="/var/lib/arena1-duel-demo-archive")
    ap.add_argument("--db",default="/var/lib/arena1-duel-stats/events.sqlite3")
    ap.add_argument("--parser",default="/opt/arena1-demo-archive/UDT_json")
    ap.add_argument("--cutter",default="/opt/arena1-demo-archive/cut-ms")
    process(ap.parse_args())

