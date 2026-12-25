"""Allowlisted read-only ARENA1 website feed. No Discord/Steam player IDs or match secrets."""
from hashlib import sha256
from pathlib import Path
import json
import os
import tempfile
import time
from checkin_timing import stage_checkin_times
from live_stats import confirmed_stats

SITE_URL="https://arena1.gg/tournaments/"
MAP_CATALOG={
    "almostlost":("Almost Lost","almost-lost.jpg"),
    "campgrounds":("Campgrounds","campgrounds.jpg"),
    "asylum":("Asylum","asylum.jpg"),
    "bloodrun":("Blood Run","blood-run.jpg"),
}
MAP_NAMES={key:name for key,(name,_) in MAP_CATALOG.items()}
MAP_SCREENSHOTS={key:f"https://arena1.gg/assets/ffa-editorial/{image}" for key,(_,image) in MAP_CATALOG.items()}
# The already-published official Almost Lost stage predates explicit map metadata.
LEGACY_STAGE_MAPS={"f14bce14771e82b7":"almostlost"}


def stage_map(state):
    selected=state.get("map",LEGACY_STAGE_MAPS.get(public_slug(state)) if state.get("announcement_message") else None)
    return selected if isinstance(selected,str) and selected in MAP_SCREENSHOTS else None


def public_slug(state):
    if state.get("public_slug"):
        return state["public_slug"]
    raw=f"ARENA1 FFA:{state['announcement_channel']}:{state['announcement_message']}"
    return sha256(raw.encode()).hexdigest()[:16]


def public_event(state,guild_id,channel_id):
    if state.get("announcement_channel")!=channel_id or not state.get("announcement_message"):
        return None
    player_data=state.get("players",{})
    phase=state.get("phase","registration")
    def names(ids):
        return [player_data[uid]["name"] for uid in ids if uid in player_data]
    groups=[]
    if phase!="cancelled":
        for key,roster in sorted(state.get("groups",{}).items(),key=lambda item:(item[0]=="FINAL",item[0])):
            group=dict(code=key,starts=state.get("schedule",{}).get(key),players=names(roster),
                       results=names(state.get("results",{}).get(key,{}).get("order",[])))
            record=state.get("results",{}).get(key,{})
            scores=record.get("scores",{})
            if scores:
                group["scores"]=[dict(name=player_data[uid]["name"],score=scores[uid]) for uid in record["order"] if uid in scores and uid in player_data]
            join=state.get("join_schedule",{}).get(key)
            if type(join) is int:
                group["join"]=join
            stats=confirmed_stats(os.getenv("ARENA1_STATS_DB"),state,key,stage_map(state))
            if stats:
                group["stats"]=stats
            groups.append(group)
    ordered=sorted(player_data,key=lambda uid:player_data[uid]["priority"])
    event=dict(id=public_slug(state),title=state["title"],description=state.get("description",""),
                starts=state.get("event_starts"),phase=phase,
                players=names(ordered) if phase!="cancelled" else [],
                checked_count=sum(bool(p["checked"]) for p in player_data.values()) if phase!="cancelled" else 0,
                groups=groups,announcement_url=f"https://discord.com/channels/{guild_id}/{channel_id}/{state['announcement_message']}")

    if window:=stage_checkin_times(state):
        opens, until=window
        if opens is not None:
            event["checkin_opens"]=opens
        event["checkin_until"]=until

    if selected_map:=stage_map(state):
        event["map"]=selected_map
    elif "map" in state and state["map"] is None:
        event["map"]=None
    for key in ("title_en","description_en"):
        if isinstance(state.get(key),str) and state[key]:
            event[key]=state[key]
    return event


def write_public_feed(target,guild_id,stages):
    data={}
    for channel,stage in stages.items():
        for state in [stage.read(),*stage.archive_states()]:
            event=public_event(state,guild_id,channel)
            if event:
                data[event["id"]]=event
    events=sorted(data.values(),key=lambda e:e["starts"] or 0,reverse=True)
    target=Path(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",dir=target.parent,prefix=".arena1-feed-",delete=False,encoding="utf-8") as f:
        tmp=Path(f.name)
        try:
            json.dump(dict(updated_at=int(time.time()),events=events),f,ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.chmod(tmp,0o644)
            os.replace(tmp,target)
        finally:
            tmp.unlink(missing_ok=True)
