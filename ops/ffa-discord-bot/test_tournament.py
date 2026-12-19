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

    def test_late_registration_and_checkin_share_the_deadline(self):
        now=int(time.time())
        self.db.prepare_announcement("Test",now+7200,"Synthetic test",456)
        t=self.db.open_checkin()
        sid="76561197960265729"
        with patch("tournament.time.time",return_value=t-1):
            self.db.register("1","Late joiner",sid)
            self.assertFalse(self.db.read()["players"]["1"]["checked"])
            self.db.checkin("1")
            self.db.register("1","Corrected nickname",sid)
            self.assertTrue(self.db.read()["players"]["1"]["checked"])
        with patch("tournament.time.time",return_value=t):
            with self.assertRaisesRegex(RuleError,"Регистрация закрыта"):
                self.db.register("2","Too late","76561197960265730")
            with self.assertRaisesRegex(RuleError,"Check-in сейчас закрыт"):
                self.db.checkin("1")
        self.assertNotIn("2",self.db.read()["players"])

    def test_automatic_checkin_deadline_and_reschedule(self):
        now=int(time.time())
        with patch("tournament.time.time",return_value=now):
            self.registrations(2)
            with self.assertRaisesRegex(RuleError,"дату и время"):
                self.db.open_checkin()
            self.db.prepare_announcement("Test",now+3900,"Synthetic",456)
            self.db.save_announcement(456,777)
        with patch("tournament.time.time",return_value=now+300):
            with self.assertRaisesRegex(RuleError,"больше часа"):
                self.db.open_checkin()
            self.assertEqual(self.db.read()["phase"],"registration")
        with patch("tournament.time.time",return_value=now+299):
            self.assertEqual(self.db.open_checkin(),now+300)
            self.assertEqual(self.db.read()["checkin_opens"],now+299)
            self.db.edit_announcement(777,"Test",now+4500,"Synthetic")
            self.assertEqual(self.db.read()["checkin_until"],now+900)
        with patch("tournament.time.time",return_value=now+899):
            self.db.checkin("1")
            self.db.checkin("2")
            with self.assertRaisesRegex(RuleError,"больше часа"):
                self.db.edit_announcement(777,"Test",now+4300,"Synthetic")
        with patch("tournament.time.time",return_value=now+900):
            reloaded=Tournament(self.path)
            with self.assertRaisesRegex(RuleError,"сейчас закрыт"):
                reloaded.checkin("2")
            reloaded.edit_announcement(777,"Test",now+1800,"Synthetic")
            self.assertEqual(reloaded.read()["checkin_until"],now+900)
            reloaded.draw("time-check",[])
            self.assertEqual(reloaded.read()["phase"],"final")

    def test_morning_checkin_local_time_and_no_expired_catchup(self):
        from datetime import datetime
        from tournament import morning_checkin_window
        def unix(value):
            return int(datetime.fromisoformat(value+"+00:00").timestamp())
        for date,nine_utc in (("2027-01-09",8),("2027-07-09",7)):
            starts=unix(date+"T14:00:00")
            morning=unix(date+f"T{nine_utc:02}:00:00")
            self.assertFalse(morning_checkin_window(starts,morning-1))
            self.assertTrue(morning_checkin_window(starts,morning))
            self.assertTrue(morning_checkin_window(starts,starts-3601))
            self.assertFalse(morning_checkin_window(starts,starts-3600))
            self.assertFalse(morning_checkin_window(morning+3600,morning))
            self.assertFalse(morning_checkin_window(starts,morning-24*3600))

    def test_morning_checkin_public_notice_claim_recovery(self):
        import asyncio
        from datetime import datetime
        from types import SimpleNamespace as NS
        from unittest.mock import AsyncMock, Mock
        from bot import sync_morning_checkins_once
        start=int(datetime.fromisoformat("2027-01-09T15:00:00+00:00").timestamp())
        now=start-5400  # Restart in the afternoon, but still before check-in closes.
        channel_id=456
        def setup(db,name,channel,message,manual=False):
            db.prepare_announcement(name,start,"Synthetic",channel)
            db.save_announcement(channel,message)
            if manual:
                db.open_checkin()
        async def process():
            refresh=AsyncMock(return_value=None)
            channel=NS(send=AsyncMock(side_effect=TimeoutError()))
            client=NS(get_channel=Mock(return_value=None),fetch_channel=AsyncMock(side_effect=OSError()))
            with patch("tournament.time.time",return_value=now):
                setup(self.db,"Public",channel_id,777)
                private=Tournament(self.path.with_name("private.sqlite3"),self.db.profiles)
                setup(private,"Private",222,888)
                manual=Tournament(self.path.with_name("manual.sqlite3"),self.db.profiles)
                setup(manual,"Manual",987,999,manual=True)
                stages={channel_id:self.db,987:manual}
                await sync_morning_checkins_once(client,121,stages,refresh)
                self.assertEqual(self.db.read()["phase"],"checkin")
                self.assertEqual(self.db.read()["checkin_until"],start-3600)
                self.assertEqual(self.db.read()["checkin_opens"],now)
                self.assertNotIn("morning_notice_claimed",self.db.read())
                self.assertEqual(private.read()["phase"],"registration")
                self.assertNotIn("morning_checkin",manual.read())
                channel.send.assert_not_called()
                client.fetch_channel.assert_awaited_once_with(channel_id)
                client.fetch_channel.side_effect=None
                client.fetch_channel.return_value=channel
                await sync_morning_checkins_once(client,121,stages,refresh)
                channel.send.assert_awaited_once()
                self.assertIn(f"<t:{start-3600}:F>",channel.send.await_args.args[0])
                self.assertTrue(channel.send.await_args.kwargs["allowed_mentions"].everyone)
                self.assertTrue(channel.send.await_args.args[0].startswith("@everyone\n"))
                self.assertIn("morning_notice_claimed",self.db.read())
                restarted={channel_id:Tournament(self.path),987:manual}
                await sync_morning_checkins_once(client,121,restarted,refresh)
                channel.send.assert_awaited_once()
            with patch("tournament.time.time",return_value=start-3600):
                late=Tournament(self.path.with_name("late.sqlite3"),self.db.profiles)
                setup(late,"Late",654,333)
                await sync_morning_checkins_once(client,121,{654:late},refresh)
                self.assertEqual(late.read()["phase"],"registration")
                channel.send.assert_awaited_once()
        asyncio.run(process())

    def test_feed_checkin_planned_actual_and_legacy_windows(self):
        from datetime import datetime
        from public_stage import public_event
        def sec(value):
            return int(datetime.fromisoformat(value+"+00:00").timestamp())
        for day, expected in (("2027-01-09","08:00"),("2027-07-09","07:00")):
            starts=sec(day+"T14:00")
            expected_opens=sec(day+"T"+expected)
            state=dict(phase="registration",title="Stage",announcement_channel=456,
                       announcement_message=777,event_starts=starts)
            scheduled=public_event(state,121,456)
            self.assertEqual((scheduled["checkin_opens"],scheduled["checkin_until"]),(expected_opens,starts-3600))
            opened=public_event(dict(state,phase="checkin",checkin_opens=expected_opens+90,
                                     checkin_until=starts-3600),121,456)
            self.assertEqual((opened["checkin_opens"],opened["checkin_until"]),(expected_opens+90,starts-3600))
            legacy=public_event(dict(state,phase="checkin",checkin_until=starts-300),121,456)
            self.assertNotIn("checkin_opens",legacy)
            self.assertEqual(legacy["checkin_until"],starts-300)
            self.assertNotIn("checkin_until",public_event(dict(state,phase="groups"),121,456))
            self.assertNotIn("checkin_opens",public_event(dict(state,event_starts=expected_opens+3600),121,456))

    def test_discord_announcement_shows_planned_then_actual_checkin(self):
        import asyncio
        from datetime import datetime
        from types import SimpleNamespace as NS
        from unittest.mock import AsyncMock, Mock
        from bot import make_bot
        def sec(value):
            return int(datetime.fromisoformat(value+"+00:00").timestamp())
        starts=sec("2027-01-09T15:00")
        opens=sec("2027-01-09T08:00")
        until=starts-3600
        post=NS(id=777,edit=AsyncMock())
        channel=NS(id=456,get_partial_message=Mock(return_value=post))
        permissions=NS(manage_guild=False,administrator=False)
        actor=NS(guild_id=121,guild=NS(owner_id=99),channel_id=456,
                 user=NS(id=99,guild_permissions=permissions,roles=[]),permissions=permissions,
                 response=NS(is_done=Mock(return_value=False),defer=AsyncMock(),send_message=AsyncMock()))
        with patch("tournament.time.time",return_value=opens-3600):
            self.db.prepare_announcement("Stage",starts,"Synthetic",456)
            self.db.save_announcement(456,777)
        client,tree,guild=make_bot(121,0,self.db,public_channels={456})
        _,admin=tree.get_commands(guild=guild)
        async def verify():
            with patch("bot.discord.Member",NS),patch.object(client,"get_channel",return_value=channel):
                with patch("tournament.time.time",return_value=opens-1):
                    await admin.get_command("announce-refresh").callback(actor)
                self.assertIn(f"<t:{opens}:F> → <t:{until}:F>",post.edit.await_args.kwargs["content"])
                with patch("tournament.time.time",return_value=opens+90):
                    await admin.get_command("checkin").callback(actor)
                self.assertIn(f"<t:{opens+90}:F> → <t:{until}:F>",post.edit.await_args.kwargs["content"])
                with patch("tournament.time.time",return_value=until):
                    await admin.get_command("announce-refresh").callback(actor)
                self.assertIn("подтверждение участия закрыты",post.edit.await_args.kwargs["content"])
        asyncio.run(verify())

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

    def test_steam_binding_survives_withdrawal_and_is_shared_by_stages(self):
        self.registrations(1)
        first=str(OFFSET+1)
        other=str(OFFSET+2)
        d=self.checked(1)
        with self.assertRaisesRegex(RuleError,"уже привязан другой Steam"):
            self.db.register("1","Different Steam",other)
        self.assertEqual(self.db.read()["players"]["1"]["steam"],first)
        self.assertTrue(self.db.read()["players"]["1"]["checked"])
        self.db.withdraw("1")
        later=Tournament(Path(self.tmp.name)/"later.sqlite3",self.db.profiles)
        later.create("Second stage")
        with self.assertRaisesRegex(RuleError,"уже привязан другой Steam"):
            later.register("1","Different Steam",other)
        self.assertNotIn("1",later.read()["players"])
        later.register("1","Same Steam",f"https://steamcommunity.com/profiles/{first}/")
        self.assertEqual(later.player_profile("1")[1],first)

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
        self.assertEqual(len(player.commands),9)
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
                self.assertEqual(set(buttons),{"Записаться","Подтвердить участие","Группы и расписание","Участники"})
                self.assertTrue(kwargs["view"].is_persistent())
                await buttons["Участники"].callback(i)
                listing=i.response.send_message.await_args.args[0]
                self.assertIn("1. Player 1",listing)
                self.assertIn("10. Player 10",listing)
                self.assertNotIn(str(OFFSET+1),listing)
                self.assertTrue(i.response.send_message.await_args.kwargs["ephemeral"])
                with self.assertRaises(RuleError):
                    await player.get_command("participants").callback(interaction(88))
                await player.get_command("status").callback(i)
                self.assertIn(f"Группа {match} · <t:{starts}:F>",i.response.send_message.await_args.args[0])
                await buttons["Группы и расписание"].callback(i)
                self.assertIn(f"<t:{starts}:F>",i.response.send_message.await_args.args[0])
                self.assertTrue(i.response.send_message.await_args.kwargs["ephemeral"])
                await buttons["Записаться"].callback(i)
                self.assertIn("Регистрация закрыта",i.response.send_message.await_args.args[0])
                i.locale="en-US"
                await buttons["Записаться"].callback(i)
                self.assertIn("Registration is closed",i.response.send_message.await_args.args[0])
                i.response.send_modal.assert_not_called()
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
                self.assertIn("Check-in можно открыть только после регистрации",owner.response.send_message.await_args.args[0])
                await player.get_command("panel").callback(owner,True)
                self.assertFalse(owner.response.send_message.await_args.kwargs["ephemeral"])

        asyncio.run(verify())

    def test_existing_registration_announcement_and_checkin_edit_same_post(self):
        import asyncio
        from datetime import datetime, timezone
        from types import SimpleNamespace as NS
        from unittest.mock import AsyncMock, Mock
        from bot import make_bot
        self.registrations(1)
        client,tree,guild=make_bot(121,0,self.db)
        _,admin=tree.get_commands(guild=guild)
        post=NS(id=777,jump_url="https://discord.com/channels/121/456/777",edit=AsyncMock())
        channel=NS(id=456,send=AsyncMock(return_value=post),get_partial_message=Mock(return_value=post))
        permissions=NS(manage_guild=False,administrator=False)
        actor=NS(guild_id=121,guild=NS(owner_id=99),channel=channel,
                 user=NS(id=99,guild_permissions=permissions,roles=[]),permissions=permissions,
                 response=NS(is_done=Mock(return_value=False),defer=AsyncMock(),
                             send_modal=AsyncMock(),send_message=AsyncMock()))
        def fields(view):
            return {v.custom_id.rsplit(":",1)[-1] for v in view.children}
        def utc(seconds):
            return datetime.fromtimestamp(seconds,timezone.utc).strftime("%Y-%m-%d %H:%M")
        now=int(time.time())
        async def verify():
            with patch("bot.discord.Member",NS), patch.object(client,"get_channel",return_value=channel):
                await admin.get_command("open").callback(actor,"almostlost")
                channel.send.assert_not_called()
                form=actor.response.send_modal.await_args.args[0]
                form.name_field._value="ARENA1 Test"
                form.starts_field._value=utc(now+7200)
                form.description_field._value="Synthetic announcement"
                form.title_en._value="English tournament"
                form.description_en._value="English details"
                await form.on_submit(actor)
                channel.send.assert_awaited_once()
                self.assertEqual(fields(channel.send.await_args.kwargs["view"]),{"register","schedule","participants"})
                saved=self.db.read()
                self.assertEqual(saved["announcement_message"],777)
                self.assertEqual(saved["title_en"],"English tournament")
                self.assertEqual(saved["map"],"almostlost")
                posted=channel.send.await_args.args[0]
                self.assertLess(posted.index("English tournament"),posted.index("ARENA1 Test"))
                self.assertEqual(posted.count(f"<t:{saved['event_starts']}:F>"),1)
                self.assertEqual(channel.send.await_args.kwargs["embed"].image.url,"https://arena1.gg/assets/ffa-editorial/almost-lost.jpg")
                from public_stage import public_event
                exported=public_event(saved,121,456)
                self.assertEqual(exported["map"],"almostlost")
                self.assertEqual(exported["title_en"],"English tournament")
                self.assertIn("1",saved["players"])
                self.assertIn(f"<t:{saved['event_starts']}:F>",channel.send.await_args.args[0])
                with self.assertRaises(RuleError):
                    await admin.get_command("open").callback(actor)
                checkin=admin.get_command("checkin")
                self.assertEqual(checkin.parameters,[])
                await checkin.callback(actor)
                self.assertEqual(self.db.read()["checkin_until"],saved["event_starts"]-3600)
                channel.send.assert_awaited_once()
                channel.get_partial_message.assert_called_once_with(777)
                self.assertEqual(fields(post.edit.await_args.kwargs["view"]),{"register","checkin","schedule","participants"})
                self.assertIn("Регистрация и подтверждение участия открыты",post.edit.await_args.kwargs["content"])
                self.assertEqual(Tournament(self.path).read()["phase"],"checkin")
        asyncio.run(verify())

    def test_announcement_map_allowlist_and_clear(self):
        from public_stage import MAP_NAMES,MAP_SCREENSHOTS,public_event,stage_map
        starts=int(time.time())+8400
        self.assertEqual(list(MAP_NAMES.values()),["Almost Lost","Campgrounds","Asylum","Blood Run"])
        self.assertEqual(MAP_SCREENSHOTS["bloodrun"],"https://arena1.gg/assets/ffa-editorial/blood-run.jpg")
        with self.assertRaises(RuleError):
            self.db.prepare_announcement("Example",starts,"Synthetic",456,map_name="random")
        self.db.prepare_announcement("Example",starts,"Synthetic",456,map_name="bloodrun")
        self.db.save_announcement(456,777)
        with self.assertRaises(RuleError):
            self.db.edit_announcement(777,"Example",starts,"Synthetic",map_name="random")
        self.db.edit_announcement(777,"Example",starts,"Keep")
        self.assertEqual(public_event(self.db.read(),121,456)["map"],"bloodrun")
        self.db.edit_announcement(777,"Example",starts,"Clear",map_name=None)
        self.assertIsNone(public_event(self.db.read(),121,456)["map"])
        self.assertEqual(stage_map(dict(public_slug="f14bce14771e82b7",announcement_message=777)),"almostlost")
        self.assertIsNone(stage_map(dict(public_slug="f14bce14771e82b7",announcement_message=777,map=None)))

    def test_profile_nickname_survives_and_updates_archived_results(self):
        self.registrations(2)
        deadline=self.checked(2)
        with patch("tournament.time.time",return_value=deadline):
            self.db.draw("nickname-test",[])
        order=self.db.read()["groups"]["FINAL"]
        self.db.score("FINAL",order,"proof for archived final")
        before=self.db.read()
        next_event=Tournament(self.path.with_name("next-event.db"))
        next_event.create("Next")
        self.assertEqual(next_event.register("1","",str(OFFSET+1),fallback_name="Discord name"),"Player 1")
        self.assertEqual(next_event.update_nickname("1","Renamed"),"Renamed")
        old=Tournament(self.path).read()
        self.assertEqual(old["players"]["1"]["name"],"Renamed")
        self.assertEqual(old["results"],before["results"])
        self.assertEqual(old["winner"],before["winner"])
        self.assertEqual(next_event.read()["players"]["1"]["name"],"Renamed")
        side=Tournament(self.path.with_name("another-event.db"))
        side.create("Another")
        self.assertEqual(side.register("1","",str(OFFSET+1),fallback_name="Changed Discord name"),"Renamed")
        self.assertEqual(side.register("3","",str(OFFSET+3),fallback_name="Discord name"),"Discord name")
        with self.assertRaises(RuleError):
            side.update_nickname("99","Unregistered")

    def test_steam_profile_resolution_and_nickname_sync(self):
        from bot import parse_steam_profile, steam_profile_target
        sid=str(OFFSET+1)
        self.assertEqual(steam_profile_target(f"https://steamcommunity.com/profiles/{sid}/?foo=bar")[1],sid)
        self.assertEqual(steam_profile_target("https://steamcommunity.com/id/sample/")[1],None)
        with self.assertRaises(RuleError):
            steam_profile_target("https://steamcommunity.com.example/id/sample/")
        payload='<script>g_rgProfileData = '+json.dumps({"steamid":sid,"personaname":"Steam display"})+';</script>'
        self.assertEqual(parse_steam_profile(payload,sid),(sid,"Steam display"))
        self.assertIsNone(parse_steam_profile(payload,str(OFFSET+9)))
        self.assertIsNone(parse_steam_profile("not found",sid))
        self.db.create("steam")
        with self.assertRaisesRegex(RuleError,"Укажи игровой ник"):
            self.db.register("1","",sid)
        self.assertEqual(self.db.register("1","",sid,steam_nickname="Steam display"),"Steam display")
        self.assertEqual(self.db.player_profile("1"),("Steam display",sid))
        self.db.update_nickname("1","Manual")
        self.db.sync_steam_nickname("1",sid,"Steam display")
        self.assertEqual(self.db.player_profile("1"),("Manual",sid))
        self.db.sync_steam_nickname("1",sid,None)
        self.db.sync_steam_nickname("1",str(OFFSET+9),"Wrong account")
        self.assertEqual(self.db.player_profile("1"),("Manual",sid))
        self.db.sync_steam_nickname("1",sid,"New from Steam")
        self.assertEqual(self.db.read()["players"]["1"]["name"],"New from Steam")

    def test_registration_form_has_only_steam_and_manual_fallback(self):
        import asyncio
        from types import SimpleNamespace as NS
        from unittest.mock import AsyncMock, Mock
        from bot import make_bot
        self.db.create("Stage")
        _,tree,guild=make_bot(121,0,self.db)
        player,_=tree.get_commands(guild=guild)
        steam=str(OFFSET+1)
        second=str(OFFSET+2)
        def interaction(id):
            permissions=NS(manage_guild=False,administrator=False)
            return NS(guild_id=121,guild=NS(owner_id=99),permissions=permissions,
                      user=NS(id=id,guild_permissions=permissions,roles=[]),
                      response=NS(is_done=Mock(return_value=True),send_modal=AsyncMock(),
                                  defer=AsyncMock(),send_message=AsyncMock()),
                      followup=NS(send=AsyncMock()))
        async def verify():
            with patch("bot.discord.Member",NS):
                i=interaction(1)
                await player.get_command("panel").callback(i)
                view=i.response.send_message.await_args.kwargs["view"]
                await next(x for x in view.children if x.label=="Записаться").callback(i)
                form=i.response.send_modal.await_args.args[0]
                self.assertEqual([field.label for field in form.children],["Ссылка Steam или SteamID64"])
                form.steam._value=steam
                with patch("bot.lookup_steam_profile",AsyncMock(return_value=(steam,"Steam nickname"))):
                    await form.on_submit(i)
                self.assertEqual(self.db.player_profile("1"),("Steam nickname",steam))
                j=interaction(2)
                with patch("bot.lookup_steam_profile",AsyncMock(return_value=(second,None))):
                    await player.get_command("register").callback(j,second)
                self.assertNotIn("2",self.db.read()["players"])
                fallback=j.followup.send.await_args.kwargs["view"]
                await fallback.children[0].callback(j)
                nick_form=j.response.send_modal.await_args.args[0]
                nick_form.nickname._value="Fallback nick"
                await nick_form.on_submit(j)
                self.assertEqual(self.db.player_profile("2"),("Fallback nick",second))
        asyncio.run(verify())

    def test_returning_player_registers_by_button_without_a_steam_form(self):
        import asyncio
        from types import SimpleNamespace as NS
        from unittest.mock import AsyncMock, Mock
        from bot import make_bot
        self.registrations(1)
        later=Tournament(self.path.with_name("later.sqlite3"),self.db.profiles)
        later.create("Second stage")
        _,tree,guild=make_bot(121,0,self.db,{456:later})
        player,_=tree.get_commands(guild=guild)
        permissions=NS(manage_guild=False,administrator=False)
        actor=NS(guild_id=121,channel_id=456,guild=NS(owner_id=99),
                 user=NS(id=1,guild_permissions=permissions,roles=[]),permissions=permissions,
                 response=NS(is_done=Mock(return_value=True),send_modal=AsyncMock(),
                             defer=AsyncMock(),send_message=AsyncMock()),followup=NS(send=AsyncMock()))
        async def verify():
            with patch("bot.discord.Member",NS),patch("bot.lookup_steam_profile",AsyncMock()) as lookup:
                await player.get_command("panel").callback(actor)
                view=actor.response.send_message.await_args.kwargs["view"]
                await next(x for x in view.children if x.label=="Записаться").callback(actor)
                actor.response.send_modal.assert_not_called()
                lookup.assert_not_called()
                self.assertIn("Заявка сохранена",actor.followup.send.await_args.args[0])
                entry=later.read()["players"]["1"]
                self.assertEqual(entry["steam"],str(OFFSET+1))
                self.assertFalse(entry["checked"])
        asyncio.run(verify())

    def test_stages_are_isolated_by_channel_but_share_profile(self):
        import asyncio
        from types import SimpleNamespace as NS
        from unittest.mock import AsyncMock, Mock
        from bot import make_bot
        self.registrations(1)
        self.db.prepare_announcement("Original",int(time.time())+3600,"Old event",456)
        self.db.save_announcement(456,777)
        other=Tournament(self.path.with_name("stage-222.sqlite3"),self.db.profiles)
        _,tree,guild=make_bot(121,0,self.db,{222:other})
        player,admin=tree.get_commands(guild=guild)
        def interaction(channel):
            p=NS(manage_guild=False,administrator=False)
            return NS(channel_id=channel,guild_id=121,guild=NS(owner_id=1),
                      user=NS(id=1,guild_permissions=p,roles=[]),permissions=p,
                      response=NS(is_done=Mock(return_value=False),send_message=AsyncMock(),send_modal=AsyncMock()))
        async def verify():
            with patch("bot.discord.Member",NS):
                old=interaction(456)
                new=interaction(222)
                with self.assertRaises(RuleError):
                    await admin.get_command("open").callback(old)
                await admin.get_command("open").callback(new)
                picker=new.response.send_message.await_args.kwargs["view"].children[0]
                self.assertTrue(new.response.send_message.await_args.kwargs["ephemeral"])
                self.assertEqual([v.value for v in picker.options],["almostlost","campgrounds","asylum","bloodrun","none"])
                picker._values=["asylum"]
                await picker.callback(new)
                new.response.send_modal.assert_awaited_once()
                self.assertEqual(new.response.send_modal.await_args.args[0].title,"Анонс ARENA1 · Asylum")
                await player.get_command("status").callback(new)
                self.assertIn("Заявки игрока нет",new.response.send_message.await_args.args[0])
                await player.get_command("status").callback(old)
                self.assertIn("Заявка есть",old.response.send_message.await_args.args[0])
                self.assertEqual(other.player_profile("1"),("Player 1",str(OFFSET+1)))
                self.assertEqual(self.db.read()["announcement_message"],777)
                self.assertFalse(other.read())
        asyncio.run(verify())

    def test_cancel_archive_and_reuse_channel_without_losing_results(self):
        self.registrations(2)
        with self.assertRaises(RuleError):
            self.db.archive_current(self.db.read())
        self.db.cancel("ARENA1")
        cancelled=self.db.read()
        self.assertEqual(cancelled["phase"],"cancelled")
        self.assertEqual(len(cancelled["players"]),2)
        with self.assertRaises(RuleError):
            self.db.register("3","Unused",str(OFFSET+3))
        with self.assertRaises(RuleError):
            self.db.open_checkin(int(time.time())+500)
        n=self.db.archive_current(cancelled)
        self.assertFalse(self.db.read())
        self.assertEqual(self.db.archives()[0][0],n)
        self.assertEqual(self.db.archive_by_number(n)["players"],cancelled["players"])
        self.db.create("Next stage")
        self.db.register("1","New name",str(OFFSET+1))
        self.assertEqual(self.db.archive_by_number(n)["players"]["1"]["name"],"New name")
        self.db.register("2","",str(OFFSET+2))
        until=self.checked(2)
        with patch("tournament.time.time",return_value=until):
            self.db.draw("second-stage",[])
        order=self.db.read()["groups"]["FINAL"]
        self.db.score("FINAL",order,"test final")
        done=self.db.read()
        with self.assertRaises(RuleError):
            self.db.cancel("Next stage")
        n2=self.db.archive_current(done)
        self.assertEqual(self.db.archive_by_number(n2)["results"],done["results"])
        self.assertEqual(self.db.archive_by_number(n2)["winner"],done["winner"])

    def test_organizer_panel_selects_stage_and_requires_explicit_cancellation(self):
        import asyncio
        from types import SimpleNamespace as NS
        from unittest.mock import AsyncMock, Mock
        from bot import make_bot
        starts=int(time.time())+8400
        self.db.prepare_announcement("Main",starts,"Main description",456)
        self.db.save_announcement(456,777)
        alternate=Tournament(self.path.with_name("stage-222.sqlite3"),self.db.profiles)
        alternate.prepare_announcement("Alternate",starts,"Old alternate description",222)
        alternate.save_announcement(222,888)
        client,tree,guild=make_bot(121,0,self.db,{222:alternate})
        _,admin=tree.get_commands(guild=guild)
        alternate_post=NS(edit=AsyncMock())
        channel=NS(id=222,name="tournaments",get_partial_message=Mock(return_value=alternate_post),send=AsyncMock())
        permissions=NS(manage_guild=False,administrator=False)
        i=NS(guild_id=121,guild=NS(owner_id=99),channel_id=456,
             user=NS(id=99,guild_permissions=permissions,roles=[]),permissions=permissions,
             response=NS(is_done=Mock(return_value=False),defer=AsyncMock(),send_modal=AsyncMock(),
                         send_message=AsyncMock(),edit_message=AsyncMock()))
        async def verify():
            with patch("bot.discord.Member",NS),patch.object(client,"get_channel",return_value=channel):
                await admin.get_command("panel").callback(i)
                panel=i.response.send_message.await_args.kwargs["view"]
                self.assertTrue(i.response.send_message.await_args.kwargs["ephemeral"])
                select=next(x for x in panel.children if hasattr(x,"options"))
                select._values=["222"]
                await select.callback(i)
                selection=i.response.edit_message.await_args.kwargs
                self.assertIn("Alternate",selection["content"])
                selected=selection["view"]
                buttons={getattr(x,"label",None):x for x in selected.children}
                await buttons["Править анонс"].callback(i)
                map_select=i.response.send_message.await_args.kwargs["view"].children[0]
                map_select._values=["campgrounds"]
                await map_select.callback(i)
                form=i.response.send_modal.await_args.args[0]
                self.assertEqual(form.description_field.default,"Old alternate description")
                form.name_field._value="Alternate"
                form.starts_field._value=form.starts_field.default
                form.description_field._value="Edited alternate description"
                form.title_en._value="English tournament"
                form.description_en._value="English details"
                await form.on_submit(i)
                self.assertEqual(alternate.read()["description"],"Edited alternate description")
                self.assertEqual(alternate.read()["map"],"campgrounds")
                self.assertIn("**Map / Карта:** Campgrounds",alternate_post.edit.await_args.kwargs["content"])
                self.assertEqual(alternate_post.edit.await_args.kwargs["embed"].image.url,
                                 "https://arena1.gg/assets/ffa-editorial/campgrounds.jpg")
                from public_stage import public_event
                self.assertEqual(public_event(alternate.read(),121,222)["map"],"campgrounds")
                self.assertEqual(self.db.read()["description"],"Main description")
                self.assertEqual(channel.get_partial_message.call_args.args,(888,))
                channel.send.assert_not_called()
                # Reload selection after an edit changed the stored timestamp precision.
                await select.callback(i)
                selected=i.response.edit_message.await_args.kwargs["view"]
                buttons={getattr(x,"label",None):x for x in selected.children}
                i.response.send_modal.reset_mock()
                await buttons["Открыть check-in"].callback(i)
                i.response.send_modal.assert_not_called()
                self.assertEqual(alternate.read()["phase"],"checkin")
                self.assertEqual(alternate.read()["checkin_until"],alternate.read()["event_starts"]-3600)
                self.assertEqual(self.db.read()["phase"],"registration")
                await select.callback(i)
                selected=i.response.edit_message.await_args.kwargs["view"]
                buttons={getattr(x,"label",None):x for x in selected.children}
                await buttons["Отменить этап"].callback(i)
                self.assertEqual(alternate.read()["phase"],"checkin")
                confirm=i.response.send_message.await_args.kwargs["view"]
                await confirm.children[0].callback(i)
                self.assertEqual(alternate.read()["phase"],"cancelled")
                self.assertEqual(self.db.read()["phase"],"registration")
                channel.send.assert_not_called()
        asyncio.run(verify())

    def test_website_feed_is_allowlisted_and_never_contains_player_ids(self):
        from public_stage import public_event,write_public_feed
        starts=int(time.time())+120
        self.db.prepare_announcement("Public stage",starts,"Public description",222)
        self.db.save_announcement(222,888)
        self.db.register("478123456789","Display name",str(OFFSET+1))
        self.db.register("459123456789","Other player",str(OFFSET+2))
        deadline=int(time.time())+60
        self.db.open_checkin(deadline)
        self.db.checkin("478123456789")
        self.db.checkin("459123456789")
        with patch("tournament.time.time",return_value=deadline):
            self.db.draw("private seed",[])
        self.db.schedule_match("FINAL",starts)
        self.db.score("FINAL",self.db.read()["groups"]["FINAL"],"private results proof")
        state=self.db.read()
        self.assertIsNone(public_event(state,121,456))
        self.db.archive_current(state)
        self.db.update_nickname("478123456789","Updated display name")
        dst=self.path.parent/"data.json"
        write_public_feed(dst,121,{222:self.db})
        body=dst.read_text()
        published=json.loads(body)["events"]
        self.assertEqual(len(published),1)
        self.assertEqual(published[0]["title"],"Public stage")
        self.assertEqual(published[0]["groups"][0]["starts"],starts)
        self.assertEqual(published[0]["groups"][0]["results"][0],"Updated display name")
        self.assertIn("Other player",published[0]["players"])
        self.assertNotIn("478123456789",body)
        self.assertNotIn(str(OFFSET+1),body)
        self.assertNotIn("private results proof",body)
        self.assertNotIn("private seed",body)

if __name__=="__main__":unittest.main()
