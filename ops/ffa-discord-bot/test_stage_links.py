import asyncio
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import AsyncMock,Mock,patch

import discord
from bot import make_bot
from public_stage import public_slug
from tournament import Tournament


class StageLinks(TestCase):
    def test_web_buttons_are_scoped_to_public_stage(self):
        async def run(path):
            d=Tournament(path/"test.sqlite3")
            d.prepare_announcement("Test",int(time.time())+3600,"Internal sample",456)
            d.save_announcement(456,777)
            url=f"https://arena1.gg/tournaments/?stage={public_slug(d.read())}"
            post=NS(edit=AsyncMock())
            channel=NS(id=456,get_partial_message=Mock(return_value=post))
            perms=NS(manage_guild=False,administrator=False)
            actor=NS(guild_id=121,channel_id=456,guild=NS(owner_id=99),channel=channel,
                     user=NS(id=99,guild_permissions=perms,roles=[]),permissions=perms,
                     response=NS(is_done=Mock(return_value=False),defer=AsyncMock(),send_message=AsyncMock()))
            for public in (True,False):
                client,tree,guild=make_bot(121,0,d,public_file=path/"feed.json",public_channels={456} if public else {999})
                player,admin=tree.get_commands(guild=guild)
                with patch("bot.discord.Member",NS),patch.object(client,"get_channel",return_value=channel):
                    post.edit.reset_mock()
                    await admin.get_command("announce-refresh").callback(actor)
                    view=post.edit.await_args.kwargs["view"]
                    buttons={b.url for b in view.children if b.style is discord.ButtonStyle.link}
                    self.assertEqual(buttons,{url+"#players",url+"#schedule"} if public else set())
                    self.assertEqual(len(view.children),3)
                    self.assertTrue(any((b.custom_id or "").endswith(":register") for b in view.children))
                    await player.get_command("panel").callback(actor)
                    view=actor.response.send_message.await_args.kwargs["view"]
                    self.assertEqual(sum(b.style is discord.ButtonStyle.link for b in view.children),2 if public else 0)
        with tempfile.TemporaryDirectory() as t:
            asyncio.run(run(Path(t)))
