"""Isolated scheduling tests: synthetic stage and temporary database only."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from public_stage import public_event
from tournament import Tournament

STEAM_BASE=76561197960265728


class StageScheduleTests(unittest.TestCase):
    def provision(self, count, *, announced=True):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=Tournament(Path(tmp.name)/"schedule.sqlite3")
        start=int(time.time())+3600
        if announced:
            db.prepare_announcement("Schedule fixture",start,"Test only",456)
            db.save_announcement(456,789)
        else:
            db.create("Legacy")
        for n in range(1,count+1):
            db.register(str(n),f"Player {n}",str(STEAM_BASE+n))
        deadline=db.open_checkin() if announced else int(time.time())+200
        if not announced:
            db.open_checkin(deadline)
        for n in range(1,count+1):
            db.checkin(str(n))
        with patch("tournament.time.time",return_value=deadline):
            db.draw("schedule-fixture")
        return db,start

    def test_four_group_cadence_and_public_contract(self):
        db,start=self.provision(32)
        state=db.read()
        published=public_event(state,123,456)["groups"]
        self.assertEqual([g["code"] for g in published],list("ABCD"))
        self.assertEqual([g["join"] for g in published],[start+n*1500 for n in range(4)])
        self.assertEqual([g["starts"] for g in published],[start+600+n*1500 for n in range(4)])
        with patch("tournament.time.time",return_value=start+5400):
            for key,roster in state["groups"].items():
                db.score(key,roster,"Test scoreboard")
        final=public_event(db.read(),123,456)["groups"][-1]
        self.assertEqual((final["code"],final["join"],final["starts"]),("FINAL",start+6000,start+6600))

    def test_delayed_group_results_leave_warmup_for_final(self):
        db,start=self.provision(11)
        state=db.read()
        delayed=start+4100
        with patch("tournament.time.time",return_value=delayed):
            for key,roster in state["groups"].items():
                db.score(key,roster,"Test scoreboard")
        state=db.read()
        self.assertEqual(state["join_schedule"]["FINAL"],delayed)
        self.assertEqual(state["schedule"]["FINAL"],delayed+600)

    def test_direct_final_and_manual_override(self):
        db,start=self.provision(6)
        first=public_event(db.read(),123,456)["groups"][0]
        self.assertEqual((first["code"],first["join"],first["starts"]),("FINAL",start,start+600))
        db.schedule_match("FINAL",start+1100)
        second=public_event(db.read(),123,456)["groups"][0]
        self.assertEqual((second["join"],second["starts"]),(start+500,start+1100))

    def test_manual_override_does_not_shift_other_groups(self):
        db,start=self.provision(10)
        db.schedule_match("A",start+960)
        group_a,group_b=public_event(db.read(),123,456)["groups"]
        self.assertEqual((group_a["join"],group_a["starts"]),(start+360,start+960))
        self.assertEqual((group_b["join"],group_b["starts"]),(start+1500,start+2100))

    def test_old_stage_without_date_is_not_changed(self):
        db,_=self.provision(4,announced=False)
        self.assertNotIn("join_schedule",db.read())
        self.assertNotIn("automatic_schedule",db.read())
        self.assertEqual(db.read()["schedule"],{})
