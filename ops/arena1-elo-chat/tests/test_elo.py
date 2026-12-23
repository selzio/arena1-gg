import importlib.util,pathlib,sys,types,unittest
m=types.SimpleNamespace(Plugin=object,next_frame=lambda f:f)
sys.modules['minqlxtended']=m
p=pathlib.Path(__file__).resolve().parents[1]/'plugins/arena1_elo.py'
spec=importlib.util.spec_from_file_location('arena1_elo',p); mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
SID='76561197970787787' # public test profile
class ParseTest(unittest.TestCase):
    def fixture(self, privacy='public', elo=1234, games=42):
        return {'players':[{'steamid':SID,'duel':{'elo':elo,'games':games},'ffa':{'elo':1700,'games':15}}],
                'playerinfo':{SID:{'privacy':privacy,'deactivated':False,'allowRating':True}}}
    def test_public_mode(self):
        self.assertEqual((1234,42),mod.rating_lookup(self.fixture(),SID,'duel'))
        self.assertEqual((1700,15),mod.rating_lookup(self.fixture(),SID,'ffa'))
    def test_hidden(self):
        for privacy in ('private','anonymous','untracked',None):
            self.assertIsNone(mod.rating_lookup(self.fixture(privacy),SID,'duel'))
    def test_unrated(self):
        self.assertIsNone(mod.rating_lookup(self.fixture(elo=0),SID,'duel'))
        self.assertIsNone(mod.rating_lookup(self.fixture(games=0),SID,'duel'))
        self.assertIsNone(mod.rating_lookup({},SID,'duel'))
    def test_untrusted_values(self):
        self.assertIsNone(mod.rating_lookup(self.fixture(elo='1234'),SID,'duel'))
        self.assertIsNone(mod.rating_lookup(self.fixture(games=True),SID,'duel'))
        self.assertIsNone(mod.rating_lookup(self.fixture(),SID,'ca'))
        d=self.fixture();d['playerinfo'][SID]['deactivated']=True
        self.assertIsNone(mod.rating_lookup(d,SID,'duel'))
        self.assertNotIn('"',mod.clean_name('^1A";\nB'))
if __name__=='__main__':unittest.main()
