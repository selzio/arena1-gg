import json, sqlite3, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
from tournament import Tournament, RuleError, steam_id

OFFSET=76561197960265728

class Rules(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"test.db"
        self.db=Tournament(self.path)

    def registrations(self, n, cap=32):
        self.db.create("ARENA1",cap)
        for i in range(1,n+1):
            self.db.register(str(i),f"Player {i}",str(OFFSET+i))

    def checked(self,n):
        opened=int(time.time())+100
        self.db.open_checkin(opened)
        for i in range(1,n+1):
            self.db.checkin(str(i))
        return opened

    def test_full_tournament(self):
        self.registrations(36)
        d=self.checked(34)
        with self.assertRaises(RuleError): self.db.draw("test",[])
        with patch("tournament.time.time",return_value=d):
            with self.assertRaises(RuleError): self.db.draw("test",[3,2,2,1])
            self.db.draw("test",[],{str(OFFSET+i):1000+i for i in range(1,20)})
        s=Tournament(self.path).read()
        self.assertEqual([len(v) for v in s["groups"].values()],[8]*4)
        self.assertEqual(list(s["quotas"].values()),[2]*4)
        self.assertEqual(s["reserve"],["33","34"])
        self.assertNotIn("35", [x for g in s["groups"].values() for x in g])
        for p in range(40,48):self.db.admit_observer("A",str(p))
        with self.assertRaises(RuleError):self.db.admit_observer("A","48")
        old=s["groups"]["A"][0]
        self.assertEqual(self.db.substitute("A",old),"33")
        s=self.db.read()
        with self.assertRaises(RuleError):self.db.score("A",["33"]*8,"demo")
        for k,roster in s["groups"].items():self.db.score(k,roster,"signed scoreboard")
        s=self.db.read()
        self.assertEqual(s["phase"],"final")
        self.assertEqual(s["groups"]["FINAL"],[u for g in list(s["groups"].values())[:4] for u in g[:2]])
        self.db.score("FINAL",s["groups"]["FINAL"],"demo final")
        self.assertEqual(self.db.read()["winner"],"33")
        with self.assertRaises(RuleError):self.db.score("FINAL",s["groups"]["FINAL"],"overwrite")

    def test_undersubscribed(self):
        self.registrations(17)
        d=self.checked(17)
        with patch("tournament.time.time",return_value=d):
            with self.assertRaises(RuleError):self.db.draw("one",[])
            self.db.draw("one",[3,3,2])
        s=self.db.read()
        self.assertEqual(sorted(map(len,s["groups"].values())),[5,6,6])

    def test_direct_final(self):
        self.registrations(6)
        d=self.checked(6)
        with patch("tournament.time.time",return_value=d):self.db.draw("one",[])
        self.assertEqual(self.db.read()["phase"],"final")
        self.db.schedule_match("FINAL",int(time.time())+800)
        self.db.score("FINAL",list(map(str,range(1,7))),"proof")
        self.assertEqual(self.db.read()["winner"],"1")

    def test_duplicate_and_edits(self):
        self.registrations(2)
        self.db.register("1","Renamed",f"https://steamcommunity.com/profiles/{OFFSET+1}/")
        self.assertEqual(self.db.read()["players"]["1"]["priority"],1)
        with self.assertRaises(RuleError):self.db.register("3","Duplicate",str(OFFSET+1))
        with self.assertRaises(RuleError):self.db.register("3","Bad","https://example.com/")
        self.db.open_checkin(int(time.time())+120)
        with self.assertRaises(RuleError):self.db.checkin("3")
        self.db.withdraw("2")
        self.assertNotIn("2",self.db.read()["players"])

    def test_draw_source_parity(self):
        here=Path(__file__).resolve().parent
        reference=(here.parent/"ffa-seeding"/"ARENA1-Draw.html").read_text()
        actual=(here/"draw.cjs").read_text()
        src=reference.split("function randomFromSeed",1)[1].split("function csvCell",1)[0]
        self.assertIn("function randomFromSeed"+src,actual)

    def test_command_tree_is_guild_scoped(self):
        try:
            from bot import make_bot
        except ModuleNotFoundError as e:
            if e.name=="discord":self.skipTest("discord.py not installed")
            raise
        client,tree,guild=make_bot(121,0,self.db)
        self.assertEqual(tree.get_commands(),[])
        player,admin=tree.get_commands(guild=guild)
        self.assertEqual(player.name,"ffa")
        self.assertEqual(admin.name,"ffa-admin")
        self.assertEqual(len(player.commands),7)
        self.assertGreaterEqual(len(admin.commands),10)

    def test_panels_permissions_and_schedule(self):
        import asyncio
        from types import SimpleNamespace as NS
        from unittest.mock import AsyncMock, Mock
        from bot import make_bot
        self.registrations(10)
        deadline=self.checked(10)
        with patch("tournament.time.time",return_value=deadline):
            self.db.draw("test-panels",[4,4])
        state=self.db.read()
        match=next(key for key,players in state["groups"].items() if "1" in players)
        starts=deadline+3600
        self.db.schedule_match(match,starts)
        _,tree,guild=make_bot(121,0,self.db)
        player,admin=tree.get_commands(guild=guild)

        def interaction(user_id):
            permissions=NS(manage_guild=False,administrator=False)
            return NS(guild_id=121,guild=NS(owner_id=99),
                      user=NS(id=user_id,guild_permissions=permissions,roles=[]),
                      permissions=permissions,
                      response=NS(is_done=Mock(return_value=False),send_message=AsyncMock(),send_modal=AsyncMock()))

        async def verify():
            with patch("bot.discord.Member",NS):
                i=interaction(1)
                await player.get_command("panel").callback(i)
                kwargs=i.response.send_message.await_args.kwargs
                self.assertTrue(kwargs["ephemeral"])
                buttons={button.label:button for button in kwargs["view"].children}
                self.assertEqual(set(buttons),{"Записаться","Подтвердить участие","Моя заявка","Группы и расписание"})
                self.assertTrue(kwargs["view"].is_persistent())
                await buttons["Моя заявка"].callback(i)
                self.assertIn(f"Группа {match} · <t:{starts}:F>",i.response.send_message.await_args.args[0])
                await buttons["Группы и расписание"].callback(i)
                self.assertIn(f"<t:{starts}:F>",i.response.send_message.await_args.args[0])
                self.assertTrue(i.response.send_message.await_args.kwargs["ephemeral"])
                await buttons["Записаться"].callback(i)
                self.assertEqual(i.response.send_modal.await_args.args[0].title,"Регистрация ARENA1 FFA")
                with self.assertRaises(RuleError):
                    await player.get_command("panel").callback(i,True)
                with self.assertRaises(RuleError):
                    await admin.get_command("panel").callback(i)
                owner=interaction(99)
                await admin.get_command("panel").callback(owner)
                kwargs=owner.response.send_message.await_args.kwargs
                self.assertTrue(kwargs["ephemeral"])
                organizer_buttons={button.label:button for button in kwargs["view"].children}
                await organizer_buttons["Открыть check-in"].callback(i)
                self.assertIn("Только организатор",i.response.send_message.await_args.args[0])
                await organizer_buttons["Открыть check-in"].callback(owner)
                self.assertEqual(owner.response.send_modal.await_args.args[0].title,"Открыть check-in")
                await player.get_command("panel").callback(owner,True)
                self.assertFalse(owner.response.send_message.await_args.kwargs["ephemeral"])

        asyncio.run(verify())

if __name__=="__main__":unittest.main()
