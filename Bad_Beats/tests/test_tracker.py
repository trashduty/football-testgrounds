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
        rows,_,_=detect(g,base()+[play(6,4,10,28,28),play(7,5,0,35,28)],[line("spreads",-3)])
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
if __name__=="__main__": unittest.main()
