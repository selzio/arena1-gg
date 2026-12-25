"""Single-stage, serial tournament coordinator. Only the designated server may be used."""
import time
from game_control import GameControlError
from tournament import RuleError

async def advance(stage, hooks, now=None):
    """One idempotent tick. All external effects use the stage's durable identity."""
    now=int(time.time()) if now is None else int(now)
    s=stage.read()
    message=s.get("announcement_message")
    if not message or s.get("phase")=="cancelled":
        if message and s.get("autonomous"):
            await hooks.archive(s)
        return
    if not stage.enable_autonomous(message):
        return
    s=stage.read()
    if s["phase"]=="registration":
        if now>=s.get("event_starts",now+1):
            await hooks.review(s,"missed-checkin","Check-in did not open / Check-in не открылся.")
        return
    if s["phase"]=="checkin":
        if now<s["checkin_until"]:
            return
        if sum(bool(p["checked"]) for p in s["players"].values())<2:
            await hooks.review(s,"insufficient","Not enough confirmed players / Недостаточно подтверждённых игроков.")
            return
        await hooks.draw(s)
        s=stage.read()
    if s["phase"]=="done" and s.get("automation",{}).get("archived"):
        return
    if s["phase"] not in ("groups","final","done"):
        return
    await hooks.ensure_channel(s)
    await hooks.publish_draw(s)
    # Publish stored results also after a Discord-bot restart.
    for match, result in s.get("results",{}).items():
        await hooks.publish_result(s,match,result)
    if s["phase"]=="done":
        await hooks.archive(s)
        return
    pending=[k for k in s["groups"] if k not in s["results"] and (k=="FINAL")==(s["phase"]=="final")]
    if not pending:
        return
    match=min(pending,key=lambda k:s["join_schedule"][k])
    if now<s["join_schedule"][match]:
        return
    try:
        status=await hooks.request(s,match,"status")
    except GameControlError as e:
        if e.code!="not-bound":
            raise
        # If the previous game overran, move all remaining slots rather than
        # trying to start a stale or overlapping match on the single server.
        if stage.auto_reschedule(message,match,now):
            s=stage.read()
            await hooks.schedule_changed(s,match)
        status=await hooks.request(s,match,"prepare")
    phase=status["phase"]
    if phase in ("warming","armed","running"):
        credentials=status if "password" in status else await hooks.request(s,match,"access")
        await hooks.deliver(s,match,credentials)
        if phase=="warming" and now>=s["schedule"][match]:
            try:
                await hooks.request(s,match,"arm")
            except GameControlError as e:
                if e.code=="not-ready":
                    if now>s["schedule"][match]+300:
                        await hooks.review(s,match+"-ready","Missing or unexpected players / Не подтверждён состав матча.")
                    return
                raise
    elif phase in ("finished","locked"):
        result=await hooks.request(s,match,"result")
        rows=sorted(result["rows"],key=lambda row:-row["score"])
        roster={s["players"][uid]["steam"]:uid for uid in s["groups"][match]}
        if set(roster)!=set(row["steam"] for row in rows) or len(rows)!=len(roster):
            raise GameControlError("review")
        # The bridge proves the exact completed match before rotating the
        # password/clearing its slots. A crash before score is replayable.
        await hooks.request(s,match,"finish")
        await hooks.close_access(s,match)
        order=[roster[row["steam"]] for row in rows]
        scores={roster[row["steam"]]:row["score"] for row in rows}
        stage.score(match,order,"Quake Live MATCH_REPORT "+result["guid"],scores=scores)
        fresh=stage.read()
        await hooks.publish_result(fresh,match,fresh["results"][match])
        await hooks.refresh(fresh)
        if fresh["phase"]=="done":
            await hooks.archive(fresh)
    elif phase=="review":
        await hooks.review(s,match+"-review","Server data incomplete or disputed / Нужна проверка результата сервера.")
