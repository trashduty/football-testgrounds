import copy
import json
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from x_growth.dashboard import collect, decode, encode, dt, iso, METRICS, COLUMNS, SNAP_KEYS

NOW = datetime(2026,12,25,15,tzinfo=timezone.utc)
def fake_post(i, age=30, impressions=50):
    return {"id":str(i),"created_at":iso(NOW-timedelta(hours=age)), "text":"A test post",
            "public_metrics":{k:impressions if k=="impression_count" else 1 for k in METRICS}}
class Client:
    def __init__(self,*responses):self.responses=list(responses);self.calls=[]
    def get(self,path,params):
        self.calls.append((path,params))
        value=self.responses.pop(0)
        if isinstance(value,Exception):raise value
        return value
def base():
    return {"schema":1,"columns":COLUMNS,"snapshot_columns":SNAP_KEYS,"posts":[],
            "coverage_through":iso(NOW-timedelta(days=2)),"pending":None}
class Tests(unittest.TestCase):
    def test_seed(self):
        data=json.loads(Path("docs/x-analytics/data.json").read_text())
        self.assertEqual(len(decode(data)),len(data["posts"]))
        self.assertGreaterEqual(len(data["posts"]),2135)
        self.assertEqual(data["seed"]["posts"],2135)
    def test_discover_and_snapshot(self):
        c=Client({"data":[fake_post(1)],"meta":{}})
        d=collect(base(),c,100,NOW)
        self.assertEqual(d["last_run"]["read_count"],1)
        self.assertEqual(d["last_run"]["new"],1)
        self.assertEqual(decode(d)["1"]["snapshots"]["24h"][1],50)
        self.assertIsNone(d["pending"])
    def test_cap_and_resume(self):
        c=Client({"data":[fake_post(i,1) for i in range(100)],"meta":{"next_token":"next"}})
        d=collect(base(),c,100,NOW)
        self.assertEqual(d["last_run"]["read_count"],100)
        self.assertEqual(d["pending"]["next_token"],"next")
        self.assertEqual(len(c.calls),1)
        c=Client({"data":[fake_post(100,1)],"meta":{}})
        d=collect(d,c,100,NOW)
        self.assertEqual(c.calls[0][1]["next_token"],"next")
        self.assertEqual(len(d["posts"]),101)
        self.assertIsNone(d["pending"])
    def test_failure_preserves(self):
        d=collect(base(),Client({"data":[fake_post(1)],"meta":{}}),100,NOW)
        original=copy.deepcopy(d["posts"])
        d=collect(d,Client(RuntimeError("X API HTTP 429")),100,NOW+timedelta(days=1))
        self.assertEqual(d["posts"],original)
        self.assertTrue(d["last_run"]["status"].startswith("Partial"))
    def test_refresh(self):
        d=collect(base(),Client({"data":[fake_post(1,30)],"meta":{}}),100,NOW)
        t=NOW+timedelta(hours=48)
        c=Client({"data":[],"meta":{}},{"data":[fake_post(1,30,200)]})
        d=collect(d,c,100,t)
        p=decode(d)["1"]
        self.assertEqual(p["impression_count"],200)
        self.assertEqual(p["snapshots"]["24h"][1],50)
        self.assertEqual(p["snapshots"]["72h"][1],200)
        self.assertEqual(d["last_run"]["read_count"],1)
    def test_optional_topic_backfill(self):
        d=collect(base(),Client({"data":[fake_post(1,1)],"meta":{}}),100,NOW)
        p=decode(d)["1"]
        p["excerpt"]=""
        # This is an older post with a mature observation, not due for a milestone.
        p["created"]=iso(NOW-timedelta(days=60))
        p["observed"]=iso(NOW-timedelta(days=1))
        d["posts"]=[encode(p)]
        t=NOW+timedelta(days=1)
        original=copy.deepcopy(p)
        d=collect(d,Client({"data":[],"meta":{}},{"data":[fake_post(1,1,900)]}),100,t,backfill_topics=True)
        after=decode(d)["1"]
        self.assertEqual(after["excerpt"],"A test post")
        self.assertEqual(after["impression_count"],original["impression_count"])
        self.assertEqual(after["observed"],original["observed"])
        self.assertEqual(d["last_run"]["topic_backfill_reads"],1)
        self.assertEqual(d["last_run"]["topic_backfilled"],1)
        self.assertEqual(d["last_run"]["read_count"],1)
    def test_backfill_inactive(self):
        d=collect(base(),Client({"data":[fake_post(1,1)],"meta":{}}),100,NOW)
        p=decode(d)["1"]
        p["excerpt"]=""
        p["created"]=iso(NOW-timedelta(days=60))
        p["observed"]=iso(NOW-timedelta(days=1))
        d["posts"]=[encode(p)]
        c=Client({"data":[],"meta":{}})
        d=collect(d,c,100,NOW+timedelta(days=1))
        self.assertEqual(len(c.calls),1)
        self.assertEqual(d["last_run"]["topic_backfill_reads"],0)
if __name__=="__main__":unittest.main()
