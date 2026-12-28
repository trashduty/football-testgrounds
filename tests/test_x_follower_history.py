import json
import tempfile
import unittest
from datetime import datetime,timezone
from pathlib import Path
from x_growth.follower_history import local_day,merge,bootstrap,collect

class FollowerHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out=Path(self.temp.name)/"follower-history.json"
        self.geo=Path(self.temp.name)/"audience.json"
        self.geo.write_text(json.dumps({"handle":"btbanalytics1","history":[{"at":"2026-12-28T14:41:55+00:00","reported_followers":1553,"scanned":999}]}))
    def test_local_date(self):
        self.assertEqual(local_day("2026-12-29T02:00:00Z"),"2026-12-28")
    def test_seed_from_reported_count_not_scanned(self):
        data=bootstrap(self.out,self.geo)
        self.assertEqual(data["history"][0]["followers"],1553)
    def test_daily_and_dedupe(self):
        def fail(): self.fail("Should not spend another read")
        collect(self.out,self.geo,datetime(2026,12,28,15,tzinfo=timezone.utc),fail)
        collect(self.out,self.geo,datetime(2026,12,29,15,tzinfo=timezone.utc),lambda:1559)
        collect(self.out,self.geo,datetime(2026,12,29,16,tzinfo=timezone.utc),fail)
        data=json.loads(self.out.read_text())
        self.assertEqual([p["followers"] for p in data["history"]],[1553,1559])
    def test_failed_lookup_does_not_erase(self):
        collect(self.out,self.geo,datetime(2026,12,28,15,tzinfo=timezone.utc),lambda:0)
        before=self.out.read_bytes()
        def fail(): raise RuntimeError("API unavailable")
        with self.assertRaises(RuntimeError):
            collect(self.out,self.geo,datetime(2026,12,29,15,tzinfo=timezone.utc),fail)
        self.assertEqual(before,self.out.read_bytes())
    def test_unknown_count_not_zero(self):
        with self.assertRaises(ValueError):
            merge([],{"date":"2026-12-28","at":"2026-12-28T15:00:00Z","followers":None})
if __name__=="__main__": unittest.main()
