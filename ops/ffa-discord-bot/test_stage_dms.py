import asyncio
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

import discord
from bot import make_bot
from tournament import RuleError, Tournament


class StageDms(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.primary=Tournament(root/"live.db")
        self.synthetic=Tournament(root/"test.db")
        self.client,self.tree,guild=make_bot(121,0,self.primary,{222:self.synthetic},test_channels={222})
        self.player,self.admin=self.tree.get_commands(guild=guild)
        self.now=int(time.time())
        self.get_member=patch("bot.discord.Member",NS)
        self.get_member.start()
        self.addCleanup(self.get_member.stop)
        self.channel=NS(id=456,get_partial_message=Mock(return_value=NS(edit=AsyncMock())))
        self.get_chan=patch.object(self.client,"get_channel",return_value=self.channel)
        self.get_chan.start()
        self.addCleanup(self.get_chan.stop)

    def stage(self,db,channel,idnum):
        db.create("Test bracket",cap=2)
        db.prepare_announcement("Test bracket",self.now+7200,"description",channel)
        db.save_announcement(channel,idnum)
        for uid in range(1,4):
            db.register(str(uid),f"Player {uid}",str(76561197960265728+uid))
        with db.transaction() as state:
            state.update(phase="checkin",checkin_until=self.now-1)
            for v in state["players"].values():
                v["checked"]=True

    def actor(self,uid=99,channel=456):
        perms=NS(manage_guild=False,administrator=False)
        return NS(channel_id=channel,guild_id=121,guild=NS(owner_id=99),
                  user=NS(id=uid,guild_permissions=perms,roles=[]),permissions=perms,
                  response=NS(is_done=Mock(return_value=False),send_message=AsyncMock(),send_modal=AsyncMock(),
                              defer=AsyncMock(),edit_message=AsyncMock()))

    async def preview(self,i,password="ActualMatch42"):
        await self.admin.get_command("stage-access").callback(i)
        modal=i.response.send_modal.await_args.args[0]
        self.assertEqual(len(modal.children),2)
        modal.address._value="server.example:27960"
        modal.password._value=password
        await modal.on_submit(i)
        position=i.response.send_message.await_args
        self.assertTrue(position.kwargs["ephemeral"])
        self.assertNotIn(password,position.args[0])
        self.assertIn("Пароль установлен",position.args[0])
        return position.kwargs["view"].children[0], password

    async def test_arm_before_draw_sends_once_fallback_and_no_reserve(self):
        self.stage(self.primary,456,777)
        i=self.actor()
        registered={1:NS(send=AsyncMock()),2:NS(send=AsyncMock(side_effect=discord.Forbidden(NS(status=403,reason="Forbidden"),"DM closed"))),
                    3:NS(send=AsyncMock())}
        with patch.object(self.client,"get_user",side_effect=registered.get):
            confirm,password=await self.preview(i)
            self.assertTrue(all(v.send.await_count==0 for v in registered.values()))
            await confirm.callback(i)
            self.assertTrue(all(v.send.await_count==0 for v in registered.values()))
            await self.admin.get_command("draw").callback(i)
            registered[1].send.assert_awaited_once();registered[2].send.assert_awaited_once();registered[3].send.assert_not_called()
            message=registered[1].send.await_args.args[0]
            self.assertIn(password,message)
            self.assertIn("/connect server.example:27960",message)
            self.assertIn("Final / Финал",message)
            self.assertFalse(registered[1].send.await_args.kwargs["allowed_mentions"].everyone)
            self.assertIn("отправлено 1, недоступно 1",i.response.send_message.await_args.args[0])
            recipient=self.actor(2)
            await self.player.get_command("connect").callback(recipient,"FINAL")
            self.assertTrue(recipient.response.send_message.await_args.kwargs["ephemeral"])
            self.assertIn(password,recipient.response.send_message.await_args.args[0])
            with self.assertRaises(RuleError):
                await self.player.get_command("connect").callback(self.actor(3),"FINAL")
            # A pending new password is not returned. A second confirmation never duplicates delivery.
            again,next_pw=await self.preview(i,"UpdatedMatch43")
            self.assertNotEqual(password,next_pw)
            with self.assertRaises(RuleError):
                await self.player.get_command("connect").callback(recipient,"FINAL")
            await asyncio.gather(again.callback(i),again.callback(i))
            self.assertEqual([v.send.await_count for v in registered.values()],[1,1,0])
            await self.admin.get_command("access-close").callback(i,"FINAL")
            with self.assertRaises(RuleError):
                await self.player.get_command("connect").callback(recipient,"FINAL")
            raw=json.dumps(self.primary.read())
            self.assertNotIn(password,raw); self.assertNotIn(next_pw,raw); self.assertNotIn("server.example",raw)

    async def test_arm_after_draw_existing_match_access_wins_and_test_stage_never_sends(self):
        self.stage(self.primary,456,777);self.stage(self.synthetic,222,888)
        i=self.actor()
        sent=AsyncMock()
        with patch.object(self.client,"get_user",return_value=NS(send=sent)):
            await self.admin.get_command("draw").callback(i)
            sent.assert_not_called()
            scheduled=self.now+7200
            self.primary.schedule_match("FINAL",scheduled)
            await self.admin.get_command("access").callback(i,"FINAL")
            one=i.response.send_modal.await_args.args[0]
            one.address._value="other.example:27961";one.password._value="LocalOnly"
            await one.on_submit(i)
            confirm,pw=await self.preview(i)
            await confirm.callback(i)
            self.assertEqual(sent.await_count,2)
            msg=sent.await_args.args[0]
            self.assertIn("other.example:27961",msg);self.assertIn("LocalOnly",msg);self.assertNotIn(pw,msg)
            self.assertIn(f"<t:{scheduled-600}:t>",msg);self.assertIn(f"<t:{scheduled}:t>",msg)
            with self.assertRaises(RuleError):
                await self.admin.get_command("stage-access").callback(self.actor(channel=222))
            await self.admin.get_command("draw").callback(self.actor(channel=222))
            self.assertEqual(sent.await_count,2)

    async def test_no_restart_duplicates_ledger(self):
        self.stage(self.primary,456,777)
        self.primary.draw()
        self.assertTrue(self.primary.claim_match_dm(777,"FINAL","1"))
        clone=Tournament(self.primary.filename)
        self.assertFalse(clone.claim_match_dm(777,"FINAL","1"))
        self.assertFalse(clone.claim_match_dm(777,"FINAL","3"))
        self.assertFalse(clone.claim_match_dm(888,"FINAL","2"))
