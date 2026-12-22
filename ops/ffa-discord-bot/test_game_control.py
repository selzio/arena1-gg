import asyncio
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

from game_bridge import MatchLease, parse_status, report_profile
from game_control import GameControlError, UnixGameControl, active_binding

SID = ["76561197960265729","76561197960265730"]
GUID = "e3aed848-62ae-4c73-b48a-928d1e903ab7"


def stage(start,phase="final"):
    return dict(phase=phase,announcement_channel=456,announcement_message=777,
                title="Test Stage",map="campgrounds",results={},schedule={"FINAL":start},
                groups={"FINAL":["31","32"]},join_schedule={"FINAL":start-600},
                players={"31":{"steam":SID[0],"name":"Test A"},"32":{"steam":SID[1],"name":"Test B"}})


def event(kind,**data):
    return dict(TYPE=kind,DATA=dict(MATCH_GUID=GUID,**data))


class Tests(unittest.TestCase):
    def test_database_binding_rejects_other_channel_unscheduled_or_old_match(self):
        s=stage(1000)
        self.assertEqual(active_binding(s,456,"FINAL",now=999,op="prepare")["steam"],SID)
        for modified,c,k,now in ((s,457,"FINAL",999),(s,456,"A",999),(s,456,"FINAL",399),
              (s,456,"FINAL",1301),(dict(s,phase="registration"),456,"FINAL",999),
              (dict(s,map="unverified"),456,"FINAL",999)):
            with self.assertRaises(GameControlError):
                active_binding(modified,c,k,now=now,op="prepare")

    def test_status_parser_from_real_quake_shape(self):
        lines=["map: almostlost","num score ping name  lastmsg address qport rate steamid",
               f"  0   0  78 Test 1 100 127.0.0.1 345 25000 {SID[0]}"]
        self.assertEqual(parse_status(lines),("almostlost",[SID[0]]))
        with self.assertRaises(GameControlError):
            parse_status(lines[2:])

    def test_lease_matches_guid_and_steam_and_rejects_unclear_score(self):
        async def run(path):
            now=int(time.time()); state=stage(now)
            request=lambda op:active_binding(state,456,"FINAL",op=op)
            ql=NS(identity=AsyncMock(),assert_empty=AsyncMock(),prepare=AsyncMock(),arm=AsyncMock(),close=AsyncMock())
            m=MatchLease(path,ql,lambda r:(request(r["op"]),now));m.stats_alive=True
            result=await m.request(request("prepare"))
            self.assertEqual(result["phase"],"warming")
            self.assertNotIn(result["password"],path.read_text())
            m2=MatchLease(path,ql,lambda r:(request(r["op"]),now))
            self.assertEqual(m2.saved["phase"],"review")
            m.update(phase="warming")
            with self.assertRaises(GameControlError):
                await m.request(dict(request("arm"),steam=SID[::-1]))
            await m.request(request("arm"))
            profile=dict(GAME_TYPE="FFA",FACTORY="arena1ffa",MAP="campgrounds",FRAG_LIMIT=55,TIME_LIMIT=15)
            await m.observe(event("MATCH_STARTED",**profile,PLAYERS=[dict(STEAM_ID=x) for x in SID]))
            for index,sid in enumerate(SID):
                await m.observe(event("PLAYER_STATS",STEAM_ID=sid,RANK=index+1,SCORE=55-index,WARMUP=False,
                                      TIED_RANK=0,QUIT=0))
            await m.observe(event("MATCH_REPORT",**profile,ABORTED=False,RESTARTED=0,EXIT_MSG="Fraglimit hit."))
            outcome=await m.request(request("result"))
            self.assertEqual(outcome["guid"],GUID)
            self.assertEqual(outcome["rows"][0]["steam"],SID[0])
            await m.request(request("close"))
            ql.close.assert_awaited_once()
            await m.request(request("prepare"));await m.request(request("arm"))
            await m.observe(event("MATCH_STARTED",**profile,PLAYERS=[dict(STEAM_ID=x) for x in SID]))
            await m.observe(event("PLAYER_STATS",STEAM_ID=SID[0],RANK=1,SCORE=55,WARMUP=False,TIED_RANK=1))
            with self.assertRaises(GameControlError):
                await m.request(request("result"))
        with tempfile.TemporaryDirectory() as d:
            asyncio.run(run(Path(d)/"lease"))

    def test_unix_boundary_checks_binding_and_rejects_steam_mismatch(self):
        async def run(path):
            async def handle(reader, writer):
                req=json.loads(await reader.readline())
                bad=dict(v=1,ok=True,channel=req["channel"],message=req["message"],match=req["match"],
                         map=req["map"],phase="finished",guid=GUID,rows=[dict(steam=SID[0],score=55)])
                writer.write(json.dumps(bad).encode()+b"\n");await writer.drain();writer.close()
            listener=await asyncio.start_unix_server(handle,path=path)
            async with listener:
                req=active_binding(stage(1000),456,"FINAL",now=999,op="result")
                with self.assertRaises(GameControlError):
                    await UnixGameControl(path,"arena.example:27961").request(req)
        with tempfile.TemporaryDirectory(dir="/tmp") as d:
            asyncio.run(run(Path(d)/"ql.sock"))

    def test_discord_prepare_requires_confirmation_role_exact_channel_and_privacy(self):
        from bot import make_bot
        state=stage(int(time.time())+10)
        tournament=NS(read=lambda:state,filename="temp",player_profile=lambda uid:(None,None))
        control=NS(address="arena.example:27961",request=AsyncMock(
            side_effect=lambda b:dict(password="a"*32,phase="warming")))
        client,tree,guild=make_bot(121,0,tournament,public_channels={456},game_control=control,game_channel=456)
        player,admin=tree.get_commands(guild=guild)
        operation=admin.get_command("game").get_command("prepare").callback
        def interact(uid,cid):
            perms=NS(manage_guild=True,administrator=True)
            return NS(guild_id=121,guild=NS(owner_id=99),channel_id=cid,user=NS(id=uid,roles=[],guild_permissions=perms),
                      permissions=perms,response=NS(is_done=Mock(return_value=False),defer=AsyncMock(),send_message=AsyncMock()))
        async def verify():
            with patch("bot.discord.Member",NS):
                for user,cid,confirm in ((1,456,True),(99,457,True),(99,456,False)):
                    with self.assertRaises(ValueError):
                        await operation(interact(user,cid),"FINAL",confirm)
                control.request.assert_not_called()
                owner=interact(99,456);await operation(owner,"FINAL",True)
                self.assertNotIn("a"*32,owner.response.send_message.await_args.args[0])
                self.assertTrue(owner.response.send_message.await_args.kwargs["ephemeral"])
                allowed=interact(31,456)
                await player.get_command("connect").callback(allowed,"FINAL")
                self.assertIn("a"*32,allowed.response.send_message.await_args.args[0])
                self.assertTrue(allowed.response.send_message.await_args.kwargs["ephemeral"])
                control.request.side_effect=None
                control.request.return_value=dict(phase="locked")
                with self.assertRaisesRegex(ValueError,"сейчас закрыта"):
                    await player.get_command("connect").callback(interact(31,456),"FINAL")
                with self.assertRaises(ValueError):
                    await player.get_command("connect").callback(interact(55,456),"FINAL")
        asyncio.run(verify())
