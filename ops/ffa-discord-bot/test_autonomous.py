import asyncio
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch

from autonomous import advance
from game_control import GameControlError
from tournament import Tournament

class Hooks:
    def __init__(self, stage):
        self.stage=stage
        self.active=None
        self.phase=None
        self.calls=[]
        self.ensure_channel=AsyncMock()
        self.publish_draw=AsyncMock()
        self.publish_result=AsyncMock()
        self.deliver=AsyncMock()
        self.close_access=AsyncMock()
        self.schedule_changed=AsyncMock()
        self.review=AsyncMock()
        self.archive=AsyncMock()
        self.refresh=AsyncMock()

    async def draw(self,s):
        self.stage.draw(seed="test-autonomous")

    async def request(self,s,match,op):
        self.calls.append((match,op))
        if op=="status":
            if self.active!=match:
                raise GameControlError("not-bound")
            return {"phase":self.phase}
        if op=="prepare":
            assert self.phase in (None,"locked")
            self.active=match;self.phase="warming"
            return {"phase":self.phase,"password":"a"*32}
        if op=="access":
            return {"phase":self.phase,"password":"a"*32}
        if op=="arm":
            self.phase="armed"
            return {"phase":self.phase}
        if op=="result":
            return {"phase":"finished","guid":"e3aed848-62ae-4c73-b48a-928d1e903ab7",
                "rows":[{"steam":s["players"][u]["steam"],"score":55-i} for i,u in enumerate(s["groups"][match])]}
        if op=="finish":
            assert self.phase in ("finished","locked")
            self.phase="locked"
            return {"phase":self.phase}
        raise AssertionError(op)

class AutonomousTests(unittest.TestCase):
    def scenario(self,n):
        with tempfile.TemporaryDirectory() as d:
            stage=Tournament(Path(d)/"stage.sqlite3")
            start=int(time.time())+3600
            stage.prepare_announcement("Stage",start,"Test",123,map_name="almostlost")
            stage.save_announcement(123,456)
            stage.enable_autonomous(456)
            for i in range(n):
                stage.register(str(i+1),f"Player {i+1}",str(76561197960265729+i))
            stage.open_checkin()
            self.assertEqual(stage.read()["checkin_until"],start)
            for i in range(n):
                stage.checkin(str(i+1))
            hook=Hooks(stage)
            async def run():
                with patch("time.time",return_value=start):
                    await advance(stage,hook,start)
                self.assertEqual(hook.phase,"warming")
                self.assertEqual(stage.read()["phase"],"final" if n<=8 else "groups")
                self.assertEqual(sum(len(v) for v in stage.read()["groups"].values()),n)
                while stage.read()["phase"]!="done":
                    s=stage.read()
                    m=hook.active
                    launch=s["schedule"][m]
                    with patch("time.time",return_value=launch):
                        await advance(stage,hook,launch)
                    self.assertEqual(hook.phase,"armed")
                    hook.phase="finished"
                    with patch("time.time",return_value=launch+900):
                        await advance(stage,hook,launch+900)
                    s=stage.read()
                    self.assertIn(m,s["results"])
                    self.assertTrue(s["results"][m]["scores"])
                    self.assertLess(hook.calls.index((m,"result")),hook.calls.index((m,"finish")))
                    if s["phase"]!="done":
                        next_match=min((k for k in s["groups"] if k not in s["results"]),key=lambda k:s["join_schedule"][k])
                        join=s["join_schedule"][next_match]
                        with patch("time.time",return_value=join):
                            await advance(stage,hook,join)
                        self.assertEqual(hook.phase,"warming")
                s=stage.read()
                self.assertTrue(s["winner"])
                self.assertEqual(len(s["groups"]["FINAL"]),min(n,8))
                self.assertTrue(hook.archive.await_count)
                self.assertEqual(sum(op=="prepare" for _,op in hook.calls),1 if n<=8 else 3)
            asyncio.run(run())

    def test_direct_final(self):
        self.scenario(4)

    def test_groups_and_final_are_automatic(self):
        self.scenario(12)

    def test_no_draw_before_start(self):
        with tempfile.TemporaryDirectory() as d:
            stage=Tournament(Path(d)/"stage.sqlite3")
            start=int(time.time())+3600
            stage.prepare_announcement("Stage",start,"Test",123,map_name="almostlost")
            stage.save_announcement(123,456)
            stage.enable_autonomous(456)
            stage.open_checkin()
            hook=Hooks(stage)
            asyncio.run(advance(stage,hook,start-1))
            self.assertEqual(stage.read()["phase"],"checkin")
            self.assertFalse(hook.calls)
