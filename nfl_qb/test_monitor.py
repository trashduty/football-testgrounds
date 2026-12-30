import unittest
from unittest.mock import patch
from nfl_qb import monitor as m

class MonitorTests(unittest.TestCase):
    def test_master(self):
        master=m.read_master()
        self.assertEqual(len(master),32)
        self.assertEqual(master["BAL"]["Qbname"],"J.Brissett")
        self.assertTrue(all(len(q)<=512 for _,_,q in m.queries(master)))
    def test_name(self):
        self.assertTrue(m.same_player("Joe Burrow","J.Burrow"))
        self.assertFalse(m.same_player("Jake Browning","J.Burrow"))
    @patch.dict("os.environ",{"OPENAI_API_KEY":"fake"})
    @patch.object(m,"request_json")
    def test_classify_and_duplicate(self, request):
        import json
        post={"id":"123","created_at":"2026-12-29T12:00:00Z","text":"Joe Burrow is ruled out for the next game.","source_type":"reporter"}
        event={"post_id":"123","team":"CIN","category":"starter_out","player":"Joe Burrow","replacement":"","summary":"Burrow ruled out.","evidence":"Joe Burrow is ruled out"}
        request.return_value={"choices":[{"message":{"content":json.dumps({"events":[event]})}}]}
        events=m.classify([post],m.read_master())
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["priority"],"HIGH")
        s=m.empty_state()
        m.apply_events(s,events)
        m.apply_events(s,events)
        self.assertEqual(len(s["pending"]),1)
        self.assertEqual(len(s["history"]),1)
        event["evidence"]="invented evidence"
        request.return_value={"choices":[{"message":{"content":json.dumps({"events":[event]})}}]}
        self.assertEqual(m.classify([post],m.read_master()),[])
    @patch.dict("os.environ",{"X_BEARER_TOKEN":"fake","OPENAI_API_KEY":"fake","GMAIL_USERNAME":"fake","GMAIL_APP_PASSWORD":"fake"})
    @patch.object(m,"send_pending")
    @patch.object(m,"save")
    @patch.object(m,"read_state")
    @patch.object(m,"x_page")
    @patch.object(m,"classify")
    @patch.object(m,"now")
    def test_cap(self,now,classify,x_page,read,save,send):
        import datetime as dt
        now.return_value=dt.datetime(2026,12,29,12,0,tzinfo=dt.timezone.utc)
        s=m.empty_state()
        s.update({"day":"2026-12-29","used":190,"email_test_delivered_at":"2026-12-29T11:00:00Z"})
        read.return_value=s
        x_page.return_value=([],None)
        classify.return_value=[]
        m.run()
        self.assertEqual(x_page.call_count,1)
        self.assertEqual(s["used"],190)
        s["used"]=200
        m.run()
        self.assertEqual(x_page.call_count,1)
    @patch.dict("os.environ",{"OPENAI_API_KEY":"fake"})
    @patch.object(m,"classify",side_effect=RuntimeError("AI unavailable"))
    def test_fallback(self, classify):
        post={"id":"456","text":"Joe Burrow is ruled out for the next game.","source_type":"reporter","created_at":"2026-12-29T12:00:00Z"}
        s=m.empty_state()
        events=m.classify_resilient([post],m.read_master(),s)
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["team"],"CIN")
        self.assertEqual(events[0]["priority"],"MEDIUM")
        self.assertIn("manual review",events[0]["summary"])
        self.assertEqual(s["classification_mode"],"rules fallback")
        m.classify_resilient([post],m.read_master(),s)
        self.assertEqual(classify.call_count,1)
    def test_fallback_ignores_unrelated(self):
        post={"id":"123","text":"Joe Burrow threw for 300 yards yesterday.","source_type":"reporter","created_at":"2026-12-29T12:00:00Z"}
        self.assertEqual(m.fallback_classify([post],m.read_master()),[])
if __name__=="__main__":
    unittest.main()
