import json
from pathlib import Path
import tempfile
import unittest

from pull_feed import update


def payload(t,**data):
    return json.dumps({"updated_at":t,"events":[{"id":"test","title":"Test","phase":"registration",**data}]}).encode()


class RelayTest(unittest.TestCase):
    def test_atomic_monotonic_validation(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"data.json"
            self.assertTrue(update(payload(1000),path,1000))
            original=path.read_bytes()
            self.assertFalse(update(payload(998),path,1000))
            with self.assertRaises(ValueError):update(payload(750),path,1000)
            with self.assertRaises(ValueError):update(payload(1150),path,1000)
            with self.assertRaises(ValueError):update(payload(1001,group={"steam_id":"not-public"}),path,1001)
            with self.assertRaises(ValueError):update(b"not json",path,1001)
            self.assertEqual(path.read_bytes(),original)
            self.assertTrue(update(payload(1001),path,1001))
            self.assertEqual(path.stat().st_mode&0o777,0o644)
            self.assertEqual(list(Path(d).iterdir()),[path])
