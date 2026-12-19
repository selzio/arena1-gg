import asyncio
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import AsyncMock, Mock, patch

from bot import make_bot
from tournament import Tournament, RuleError, automatic_final_quotas

OFFSET=76561197960265728

def entries(db,n):
    db.create("Test")
    for i in range(1,n+1):
        db.register(str(i),f"Test {i}",str(OFFSET+i))
    deadline=int(time.time())+120
    db.open_checkin(deadline)
    for i in range(1,n+1):
        db.checkin(str(i))
    return deadline

class AutoDraw(TestCase):
    def test_all_supported_roster_sizes_with_saved_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            for n in range(2,33):
                with self.subTest(players=n):
                    db=Tournament(Path(tmp)/f"test-{n}.sqlite3")
                    deadline=entries(db,n)
                    with patch("tournament.time.time",return_value=deadline):
                        db.draw()
                    s=db.read()
                    self.assertRegex(s["seed"],r"^[0-9a-f]{12}$")
                    self.assertEqual(sum(map(len,s["groups"].values())),n)
                    if n<=8:
                        self.assertEqual(list(s["groups"]),["FINAL"])
                        self.assertEqual(s["quotas"],{})
                    else:
                        sizes=[len(g) for g in s["groups"].values()]
                        quotas=list(s["quotas"].values())
                        self.assertEqual(quotas,automatic_final_quotas(sizes,s["seed"]))
                        self.assertEqual(sum(quotas),8)
                        self.assertTrue(all(2<=q<=size for q,size in zip(quotas,sizes)))
                        self.assertTrue(all(q1>=q2 for size1,q1 in zip(sizes,quotas)
                                            for size2,q2 in zip(sizes,quotas) if size1>size2))
                    with self.assertRaises(RuleError):
                        db.draw()
                    self.assertEqual(db.read()["seed"],s["seed"])

    def test_organizer_panel_draw_without_form(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Tournament(Path(tmp)/"test.sqlite3")
            deadline=entries(db,2)
            async def run():
                client,tree,guild=make_bot(121,0,db)
                _,admin=tree.get_commands(guild=guild)
                perms=NS(manage_guild=False,administrator=False)
                actor=NS(guild_id=121,channel_id=456,guild=NS(owner_id=99),
                         user=NS(id=99,guild_permissions=perms,roles=[]),permissions=perms,
                         response=NS(is_done=Mock(return_value=False),defer=AsyncMock(),
                                     send_message=AsyncMock(),send_modal=AsyncMock()))
                with patch("bot.discord.Member",NS),patch("tournament.time.time",return_value=deadline):
                    await admin.get_command("panel").callback(actor)
                    view=actor.response.send_message.await_args.kwargs["view"]
                    self.assertFalse(view.seeding.disabled)
                    await view.seeding.callback(actor)
                    actor.response.send_modal.assert_not_called()
                    self.assertEqual(db.read()["phase"],"final")
                    self.assertIn(db.read()["seed"],actor.response.send_message.await_args.args[0])
            asyncio.run(run())
