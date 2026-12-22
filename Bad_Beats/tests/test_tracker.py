import sys, unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tracker import *

def game(h=28,a=21):
    return Game("NFL","g",2026,"15","REG",datetime(2026,12,20,18,tzinfo=timezone.utc),
                "Kansas City Chiefs","Las Vegas Raiders",norm("Kansas City Chiefs"),norm("Las Vegas Raiders"),h,a,True,21,10)
def play(i,q,s,h,a): return Play(str(i),q,s,h,a,"test")
def base():
    return [play(1,1,900,0,0),play(2,2,0,21,10),play(3,3,300,28,14),play(4,4,900,28,14),play(5,4,120,28,14)]
def line(market="spreads",val=-7.5,book="circasports"):
    g=game()
    return dict(sport=g.sport,game_id=g.game_id,season=g.season,week=g.week,kickoff_utc=iso(g.kickoff),home=g.home,away=g.away,
                book=book,market=market,line=val,snapshot_utc=iso(g.kickoff-timedelta(minutes=1)),snapshot_age_minutes=1)
class TestTracker(unittest.TestCase):
    def test_spread(self):
        rows,half,two=detect(game(),base()+[play(6,4,18,28,20),play(7,4,18,28,21),play(8,4,0,28,21)],[line()])
        self.assertEqual((half,two),((21,10),(28,14)))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["classification"],"win_to_loss")
        self.assertEqual(rows[0]["final_margin"],-.5)
        self.assertEqual(rows[0]["losing_side"],game().home)
    def test_total(self):
        rows,_,_=detect(game(),base()+[play(6,4,10,28,20),play(7,4,10,28,21)],[line("totals",47.5)])
        self.assertEqual(rows[0]["losing_side"],"Under")
        self.assertEqual(rows[0]["winning_side"],"Over")
    def test_push(self):
        rows,_,_=detect(game(),base()+[play(6,4,10,28,20),play(7,4,10,28,21)],[line("spreads",-8)])
        self.assertEqual([r["classification"] for r in rows],["win_to_push","push_to_loss"])
        self.assertEqual([r["final_reversal"] for r in rows],[0,1])
    def test_roller_coaster(self):
        rows,_,_=detect(game(35,21),base()+[play(6,4,90,28,21),play(7,4,20,35,21)],[line()])
        self.assertEqual([r["classification"] for r in rows],["win_to_loss","loss_to_win"])
        self.assertEqual(rows[-1]["reversal_count"],2)
    def test_ot(self):
        g=Game(**{**game(35,28).__dict__,"half_home":21,"half_away":10})
        rows,_,_=detect(g,base()+[play(6,4,90,28,21),play(7,4,10,28,28),play(8,5,0,35,28)],[line("spreads",-3)])
        self.assertEqual([r["window"] for r in rows],["Q4","OT"])
        self.assertEqual(rows[0]["final_reversal"],0)
    def test_boundary(self):
        rows,_,two=detect(game(),base()[:-1]+[play(8,4,123,28,21),play(9,4,112,28,21)],[line()])
        self.assertEqual(rows[0]["window"],"BOUNDARY_REVIEW")
        self.assertIsNone(two)
    def test_mismatch(self):
        with self.assertRaisesRegex(ValueError,"final_score_mismatch"): detect(game(),base(),[line()])
    def test_snapshot(self):
        g=game()
        event={"id":"api","commence_time":iso(g.kickoff),"home_team":g.away,"away_team":g.home,"bookmakers":[{"key":"circasports","markets":[{"key":"spreads","last_update":iso(g.kickoff-timedelta(minutes=2)),"outcomes":[{"name":g.away,"point":7.5,"price":-110},{"name":g.home,"point":-7.5,"price":-110}]}]}]}
        snap={"timestamp":iso(g.kickoff-timedelta(minutes=1)),"data":[event]}
        self.assertEqual(extract_lines(g,snap,{})[0]["line"],-7.5)
        snap["timestamp"]=iso(g.kickoff)
        self.assertEqual(extract_lines(g,snap,{}),[])
    def test_reference(self):
        a=line(book="circasports"); a["snapshot_age_minutes"]=20
        b=line(book="draftkings")
        self.assertEqual(reference_lines([a,b])["spreads"]["book"],"draftkings")
    def test_missing_market_retry(self):
        class Stub:
            def __init__(self): self.calls=0
            def snapshot(self,*args):
                self.calls+=1
                if self.calls==2: raise ApiError("unavailable")
                return {"timestamp":iso(game().kickoff-timedelta(minutes=1)),"data":[]}
        stub=Stub()
        rows,error=collect_lines(stub,game(),{},[line()])
        self.assertEqual(len(rows),1)
        self.assertEqual(error,"unavailable")
    def test_early_score_correction_does_not_block_late(self):
        plays=base()[:2]+[play("replay",3,600,21,9)]+base()[2:]+[play(6,4,18,28,21)]
        audit=[]
        rows,half,two=detect(game(),plays,[line()],audit)
        self.assertEqual((half,two),((21,10),(28,14)))
        self.assertEqual(rows[0]["classification"],"win_to_loss")
        self.assertIn("pre_window_correction_retained",[r["resolution"] for r in audit])
    def test_clock_increase_before_two_minutes(self):
        plays=base()[:4]+[play("a",4,405,28,14),play("b",4,415,28,14)]+base()[4:]+[play(6,4,18,28,21)]
        audit=[]
        rows,_,two=detect(game(),plays,[line()],audit)
        self.assertEqual(two,(28,14))
        self.assertEqual(rows[0]["window"],"Q4")
        self.assertIn("kept_provider_order",[r["resolution"] for r in audit])
    def test_clock_crosses_boundary_backward(self):
        plays=base()[:-1]+[play(5,4,119,28,21),play(6,4,123,28,21),play(7,4,105,28,21)]
        rows,_,two=detect(game(),plays,[line()])
        self.assertEqual(rows[0]["window"],"BOUNDARY_REVIEW")
        self.assertIsNone(two)
    def test_clock_adjustment_within_two_minutes(self):
        rows,_,two=detect(game(),base()+[play(6,4,95,28,14),play(7,4,99,28,14),play(8,4,18,28,21)],[line()])
        self.assertEqual(rows[0]["window"],"Q4")
        self.assertEqual(two,(28,14))
    def test_late_unresolved_decrease_remains_review(self):
        plays=base()+[play(6,4,90,28,21),play(7,4,70,28,14),play(8,4,10,28,21)]
        with self.assertRaisesRegex(ValueError,"unresolved_late_score_correction"):
            detect(game(),plays,[line()])
    def test_isolated_non_scoring_stale_row(self):
        plays=base()+[Play("6",4,85,28,10,"timeout",False,"no_play"),
                      Play("7",4,80,28,14,"incomplete pass",False,"pass"),play(8,4,10,28,21)]
        audit=[]
        rows,_,_=detect(game(),plays,[line()],audit)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["play_id"],"8")
        self.assertIn("restored_previous_score",[r["resolution"] for r in audit])
    def test_explicit_overturned_score_not_counted(self):
        plays=base()+[Play("6",4,90,28,21,"Touchdown",True,"pass"),
                      Play("7",4,90,28,14,"Replay ruling was reversed",False,"no_play"),
                      Play("8",4,10,28,21,"Touchdown",True,"pass")]
        rows,_,_=detect(game(),plays,[line()])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["play_id"],"8")
    def test_ambiguous_late_score_jump_rejected(self):
        plays=base()+[play(6,4,10,35,21)]
        with self.assertRaisesRegex(ValueError,"ambiguous_late_score_jump"):
            detect(game(35,21),plays,[line()])
    def test_unconfirmed_late_score_change(self):
        with self.assertRaisesRegex(ValueError,"unconfirmed_late_score_change"):
            detect(game(),base()+[Play("6",4,12,28,21,"Timeout",False,"no_play")],[line()])
    def test_timeout_stale_score_before_extra_point(self):
        plays=base()+[Play("6",4,110,28,20,"Touchdown",True,"run"),
                      Play("7",4,110,28,14,"Timeout #2 at 01:50",False,"no_play"),
                      Play("8",4,106,28,21,"Extra point is GOOD",True,"extra_point")]
        audit=[]
        rows,_,_=detect(game(),plays,[line()],audit)
        self.assertEqual(rows[0]["play_id"],"8")
        self.assertEqual(rows[0]["score_before"],"28-20")
        self.assertIn("restored_confirmed_touchdown",[r["resolution"] for r in audit])
    def test_timeout_stale_score_before_two_point_try(self):
        g=game(28,22)
        plays=base()+[Play("6",4,31,28,20,"Touchdown",True,"pass"),
                      Play("7",4,31,28,14,"Timeout #1 at 00:31",False,"no_play"),
                      Play("8",4,25,28,22,"TWO-POINT CONVERSION ATTEMPT SUCCEEDS",True,"pass")]
        rows,_,_=detect(g,plays,[line()])
        self.assertEqual(rows[0]["play_id"],"8")
        self.assertEqual(rows[0]["score_before"],"28-20")
    def test_unconfirmed_touchdown_timeout_still_review(self):
        plays=base()+[Play("6",4,110,28,20,"Touchdown",True,"run"),
                      Play("7",4,110,28,14,"Timeout #2 at 01:50",False,"no_play"),
                      Play("8",4,10,28,21,"Score altered",True,"pass")]
        with self.assertRaisesRegex(ValueError,"unresolved_late_score_correction"):
            detect(game(),plays,[line()])
    def test_scoring_description_can_confirm_conversion(self):
        rows,_,_=detect(game(),base()+[Play("6",4,12,28,20,"Touchdown",True,"pass"),
                              Play("7",4,12,28,21,"Extra point is GOOD",False,"extra_point")],[line()])
        self.assertEqual(rows[0]["play_id"],"7")
    def test_official_halftime_is_context_not_blocker(self):
        g=Game(**{**game().__dict__,"half_home":20,"half_away":10})
        rows,half,_=detect(g,base()+[play(6,4,10,28,21)],[line()])
        self.assertEqual(half,(20,10))
        self.assertEqual(len(rows),1)
if __name__=="__main__": unittest.main()
