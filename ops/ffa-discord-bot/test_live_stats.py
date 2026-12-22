from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from live_stats import confirmed_stats, ingest, private_connection
from public_stage import public_event

A, B, C=("7656119800000000"+str(n) for n in (1,2,3))
T=1800000000


class LiveStatsTest(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"stats.sqlite3"
        self.guid=str(uuid4())
        self.db=private_connection(self.path)
        self.addCleanup(self.db.close)
        self.state={
            "title":"test", "phase":"done", "event_starts":T, "public_slug":"test",
            "announcement_channel":"guild_channel", "announcement_message":"message",
            "map":"almostlost", "groups":{"A":["alice","bob"]}, "schedule":{"A":T},
            "players":{
                "alice":{"steam":A,"name":"Alice <3","priority":1,"checked":True},
                "bob":{"steam":B,"name":"Bob","priority":2,"checked":True},
            },
            "results":{"A":{"order":["bob","alice"],"proof":"stats:"+self.guid}},
        }

    def send(self,kind,data,t=T):
        return ingest(self.db,json.dumps({"TYPE":kind,"DATA":dict(MATCH_GUID=self.guid,**data)}).encode(),t)

    def start(self,**changes):
        data={"MAP":"almostlost","GAME_TYPE":"FFA","FRAG_LIMIT":55,"TIME_LIMIT":15,
              "PLAYERS":[{"STEAM_ID":A,"TEAM":0},{"STEAM_ID":B,"TEAM":"FREE"},{"STEAM_ID":C,"TEAM":"SPECTATOR"}]}
        data.update(changes)
        return self.send("MATCH_STARTED",data)

    def player(self,uid,score,**changes):
        data={"SCORE":score,"KILLS":score+1,"DEATHS":4,"PLAY_TIME":240,"WARMUP":False,
              "ABORTED":False,"QUIT":0,"STEAM_ID":uid,
              "WEAPONS":{"RAILGUN":{"H":3,"S":5,"K":1},"ROCKET":{"H":9,"S":3,"K":1}}}
        data.update(changes)
        return self.send("PLAYER_STATS",data,T+600)

    def end(self,**changes):
        data={"MAP":"almostlost","GAME_TYPE":"FFA","ABORTED":False,"RESTARTED":0}
        data.update(changes)
        return self.send("MATCH_REPORT",data,T+602)

    def rows(self):
        return confirmed_stats(self.path,self.state,"A","almostlost",T+609)

    def run_good(self):
        self.assertTrue(self.start())
        self.assertTrue(self.player(A,55))
        self.assertTrue(self.player(B,21))
        self.assertTrue(self.end())

    def test_public_order_and_weapon_accuracy(self):
        self.run_good()
        rows=self.rows()
        self.assertEqual([v["name"] for v in rows],["Bob","Alice <3"])
        self.assertEqual([v["frags"] for v in rows],[21,55])
        self.assertEqual(rows[0]["weapons"]["railgun"]["accuracy_pct"],60.0)
        self.assertNotIn("accuracy_pct",rows[0]["weapons"]["rocket"])
        with patch("public_stage.time.time",return_value=T+609), patch("live_stats.time.time",return_value=T+609), patch.dict("public_stage.os.environ",{"ARENA1_STATS_DB":str(self.path)}):
            event=public_event(self.state,"server","guild_channel")
        self.assertEqual(event["groups"][0]["results"],["Bob","Alice <3"])
        self.assertEqual(event["groups"][0]["stats"],rows)
        self.assertNotIn(self.guid,json.dumps(event))
        self.assertNotIn(A,json.dumps(event))
        self.assertNotIn("proof",json.dumps(event))

    def test_spectators_warmup_and_dupes(self):
        self.assertTrue(self.start())
        self.assertFalse(self.start())
        self.assertFalse(self.player(C,99,WARMUP=True))
        self.assertTrue(self.player(C,99,TEAM=3,PLAY_TIME=0))
        self.assertTrue(self.player(A,40,QUIT=1))
        self.assertTrue(self.player(A,55))
        self.assertFalse(self.player(A,55))
        self.assertTrue(self.player(B,21))
        self.end()
        self.assertEqual(len(self.rows()),2)

    def test_quit_nonfinal_abort_and_late_start(self):
        self.start()
        self.player(A,55)
        self.player(B,21,QUIT=1)
        self.assertIsNone(self.rows())
        self.end(ABORTED=True)
        self.assertIsNone(self.rows())

    def test_unknown_live_player_prevents_export(self):
        self.start()
        self.assertTrue(self.send("PLAYER_DEATH",{"WARMUP":False,"KILLER":{"TEAM":0,"STEAM_ID":C},"VICTIM":{"TEAM":0,"STEAM_ID":A}},T+5))
        self.player(A,55);self.player(B,21);self.end()
        self.assertIsNone(self.rows())

    def test_private_public_separation_and_fail_closed(self):
        self.assertFalse(self.start(GAME_TYPE="DUEL"))
        self.assertFalse(self.start(INSTAGIB=1))
        self.assertFalse(self.player(A,55))
        self.run_good()
        self.state["results"]["A"]["proof"]="operator-reviewed"
        self.assertIsNone(self.rows())
        self.state["results"]["A"]["proof"]="stats:"+self.guid
        self.state["schedule"]["A"]=T-2000
        self.assertIsNone(self.rows())

    def test_durable_private_database(self):
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)
        self.run_good()
        with closing(private_connection(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM matches").fetchone()[0],1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM events").fetchone()[0],4)
        self.assertIsNone(confirmed_stats(self.path,self.state,"A","different-map",T+609))


if __name__=="__main__":
    unittest.main()
