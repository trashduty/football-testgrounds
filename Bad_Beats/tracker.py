"""BTB closing-line / late-scoring tracker. No X publishing or model writes."""
from __future__ import annotations
import argparse, csv, json, os, re, time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from dataclasses import dataclass

UTC = timezone.utc
ET = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parent
BOOKS = ("circasports", "draftkings", "fanduel", "betmgm", "betrivers",
         "williamhill_us", "fanatics", "espnbet")
MARKETS = ("spreads", "totals")
SPORT_KEYS = {"NFL":"americanfootball_nfl", "CFB":"americanfootball_ncaaf"}
NFL_TEAMS = dict(zip(
    "ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LV LAC LAR MIA MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WAS".split(),
    "Arizona Cardinals|Atlanta Falcons|Baltimore Ravens|Buffalo Bills|Carolina Panthers|Chicago Bears|Cincinnati Bengals|Cleveland Browns|Dallas Cowboys|Denver Broncos|Detroit Lions|Green Bay Packers|Houston Texans|Indianapolis Colts|Jacksonville Jaguars|Kansas City Chiefs|Las Vegas Raiders|Los Angeles Chargers|Los Angeles Rams|Miami Dolphins|Minnesota Vikings|New England Patriots|New Orleans Saints|New York Giants|New York Jets|Philadelphia Eagles|Pittsburgh Steelers|Seattle Seahawks|San Francisco 49ers|Tampa Bay Buccaneers|Tennessee Titans|Washington Commanders".split("|")))
NFL_TEAMS.update({"LA":"Los Angeles Rams", "WSH":"Washington Commanders"})

def dt(value):
    return datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(UTC)

def iso(value):
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

def norm(value):
    return re.sub(r"[^a-z0-9]", "", str(value).lower())

def read_csv(path):
    if not path.exists(): return []
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)

@dataclass(frozen=True)
class Game:
    sport: str
    game_id: str
    season: int
    week: str
    season_type: str
    kickoff: datetime
    home: str
    away: str
    home_id: str
    away_id: str
    final_home: int | None
    final_away: int | None
    completed: bool
    half_home: int | None = None
    half_away: int | None = None
    @property
    def key(self): return self.sport, self.game_id

@dataclass(frozen=True)
class Play:
    id: str
    period: int
    seconds: int | None
    home: int
    away: int
    text: str

class ApiError(Exception): pass

class Client:
    def __init__(self, max_credits):
        import requests
        self.session = requests.Session()
        self.max_credits = max_credits
        self.credits = 0
        self.cache = {}
    def get(self, service, path, params):
        if service == "odds":
            key = os.getenv("ODDS_API_KEY")
            if not key: raise ApiError("ODDS_API_KEY missing")
            url = "https://api.the-odds-api.com/v4/" + path
            params = {**params, "apiKey":key}
            headers = {}
        else:
            key = os.getenv("CFBD_API_KEY")
            if not key: raise ApiError("CFBD_API_KEY missing")
            url = "https://api.collegefootballdata.com/" + path
            headers = {"Authorization":f"Bearer {key}"}
        for attempt in range(3):
            if service == "odds":
                if self.credits + 20 > self.max_credits:
                    raise ApiError("Odds API per-run credit ceiling reached")
                self.credits += 20  # conservative estimate, corrected by response header
            try:
                r = self.session.get(url, params=params, headers=headers, timeout=60)
            except Exception:
                if attempt == 2: raise ApiError(f"{service} network failure")
                time.sleep(2**attempt)
                continue
            if service == "odds":
                reported = r.headers.get("x-requests-last")
                if reported and reported.isdigit(): self.credits += int(reported)-20
                print(f"Odds credits this run: {self.credits}; remaining: {r.headers.get('x-requests-remaining','unknown')}", flush=True)
            if r.status_code == 200:
                try: return r.json()
                except ValueError: raise ApiError(f"{service} invalid JSON")
            if r.status_code not in (429,500,502,503,504) or attempt == 2:
                raise ApiError(f"{service} HTTP {r.status_code}")
            time.sleep(2**attempt)
        raise ApiError(f"{service} retries exhausted")
    def snapshot(self, sport, when):
        cache_key = sport, iso(when)
        if cache_key not in self.cache:
            data = self.get("odds",f"historical/sports/{SPORT_KEYS[sport]}/odds",
                            {"bookmakers":",".join(BOOKS),"markets":",".join(MARKETS),
                             "oddsFormat":"american","date":iso(when)})
            if not isinstance(data,dict) or "timestamp" not in data or not isinstance(data.get("data"),list):
                raise ApiError("Invalid historical snapshot envelope")
            self.cache[cache_key] = data
        return self.cache[cache_key]

def cfb_aliases():
    aliases = defaultdict(set)
    for row in read_csv(ROOT.parent/"CFB Teams Full Crosswalk.csv"):
        for col in ("btb_team_short","btb_team","cfbfastr_team","api_team"):
            name = row.get(col,"")
            if name and name != "NA": aliases[norm(name)].add(row["team_id"])
    # Only unambiguous aliases; never fuzzy match.
    return {k:next(iter(v)) for k,v in aliases.items() if len(v)==1}

def ident(sport, name, aliases):
    if sport == "NFL": return norm(NFL_TEAMS.get(name,name))
    return aliases.get(norm(name),norm(name))

def match_event(game, events, aliases):
    def matches(name, target_name, target_id):
        return (norm(name)==norm(target_name) or
                ident(game.sport,name,aliases)==target_id)
    candidates=[]
    for e in events:
        try: delta=abs((dt(e["commence_time"])-game.kickoff).total_seconds())
        except (ValueError,KeyError,TypeError): continue
        if delta>5400: continue
        h,a=e.get("home_team",""),e.get("away_team","")
        direct=matches(h,game.home,game.home_id) and matches(a,game.away,game.away_id)
        reverse=matches(a,game.home,game.home_id) and matches(h,game.away,game.away_id)
        if direct != reverse: candidates.append((e,reverse))
    return candidates[0] if len(candidates)==1 else (None,False)

LINE_FIELDS = ["sport","game_id","season","week","kickoff_utc","home","away","api_event_id",
               "book","market","line","home_or_over_price","away_or_under_price",
               "snapshot_utc","market_updated_utc","snapshot_age_minutes"]
def extract_lines(game, snapshot, aliases):
    snap=dt(snapshot["timestamp"])
    e,reverse=match_event(game,snapshot["data"],aliases)
    if e is None or snap>=min(game.kickoff,dt(e["commence_time"])): return []
    age=(game.kickoff-snap).total_seconds()/60
    if age>35: return []
    rows=[]
    for bk in e.get("bookmakers",[]):
        if bk["key"] not in BOOKS: continue
        for m in bk.get("markets",[]):
            if m["key"] not in MARKETS: continue
            updated=m.get("last_update") or bk.get("last_update")
            if not updated: continue
            try:
                if dt(updated)>=min(game.kickoff,dt(e["commence_time"])) or dt(updated)>snap: continue
            except (TypeError,ValueError): continue
            names=(e["away_team"],e["home_team"]) if reverse else (e["home_team"],e["away_team"])
            if m["key"]=="totals": names=("Over","Under")
            outcomes={o["name"]:o for o in m.get("outcomes",[])}
            try:
                first,second=(outcomes[n] for n in names)
                x,y=float(first["point"]),float(second["point"])
                if (m["key"]=="spreads" and x != -y) or (m["key"]=="totals" and x != y): continue
                if x*2 != round(x*2): continue
                p1,p2=first["price"],second["price"]
            except (KeyError,TypeError,ValueError): continue
            rows.append(dict(sport=game.sport,game_id=game.game_id,season=game.season,week=game.week,
                kickoff_utc=iso(game.kickoff),home=game.home,away=game.away,api_event_id=e["id"],book=bk["key"],
                market=m["key"],line=x,home_or_over_price=p1,away_or_under_price=p2,
                snapshot_utc=iso(snap),market_updated_utc=updated,snapshot_age_minutes=round(age,2)))
    return rows

def reference_lines(lines):
    result={}
    for market in MARKETS:
        choices=[r for r in lines if r["market"]==market]
        # Prefer a fresh closing snapshot, then source hierarchy.
        choices.sort(key=lambda r:(float(r["snapshot_age_minutes"])>15,BOOKS.index(r["book"])))
        if choices: result[market]=choices[0]
    return result

def collect_lines(client,game,aliases,existing):
    found={(r["book"],r["market"]):r for r in existing}
    # Request one second before kickoff; earlier snapshots only if a market is absent.
    for offset in (1,301,601,1201,1801):
        if len(reference_lines(list(found.values())))==2: break
        try:
            snapshot=client.snapshot(game.sport,game.kickoff-timedelta(seconds=offset))
        except ApiError as e:
            return list(found.values()), str(e)
        for r in extract_lines(game,snapshot,aliases):
            k=r["book"],r["market"]
            if k not in found or dt(r["snapshot_utc"])>dt(found[k]["snapshot_utc"]): found[k]=r
    return list(found.values()), ""

def cfbd_games(client,season,start,end):
    games=[]
    for typ in ("regular","postseason"):
        rows=client.get("cfbd","games",{"year":season,"seasonType":typ,"classification":"fbs"})
        if not isinstance(rows,list): raise ApiError("CFBD games schema unexpected")
        for r in rows:
            if not r.get("startDate") or r.get("startTimeTBD"): continue
            kickoff=dt(r["startDate"])
            if not start<=kickoff.astimezone(ET).date()<=end: continue
            def half(side):
                scores=r.get(side+"LineScores") or []
                return sum(scores[:2]) if len(scores)>=2 and all(x is not None for x in scores[:2]) else None
            games.append(Game("CFB",str(r["id"]),season,str(r["week"]),typ,kickoff,
                r["homeTeam"],r["awayTeam"],str(r["homeId"]),str(r["awayId"]),
                r.get("homePoints"),r.get("awayPoints"),bool(r.get("completed")),half("home"),half("away")))
    return games

def nfl_games(season,start,end):
    import nflreadpy as nfl
    rows=nfl.load_schedules(season).to_dicts()
    games=[]
    for r in rows:
        day=date.fromisoformat(str(r["gameday"]))
        if not start<=day<=end or not r.get("gametime"): continue
        if r.get("game_type") not in ("REG","WC","DIV","CON","SB"): continue
        kickoff=datetime.fromisoformat(f"{day}T{r['gametime']}").replace(tzinfo=ET).astimezone(UTC)
        h,a=r["home_team"],r["away_team"]
        final=r.get("home_score") is not None and r.get("away_score") is not None and r.get("result") is not None
        games.append(Game("NFL",r["game_id"],season,str(r["week"]),r["game_type"],kickoff,
                          NFL_TEAMS.get(h,h),NFL_TEAMS.get(a,a),ident("NFL",h,{}),ident("NFL",a,{}),
                          r.get("home_score"),r.get("away_score"),final))
    return games

def nfl_plays(season,ids):
    import nflreadpy as nfl
    data=nfl.load_pbp(season)
    cols=["game_id","play_id","qtr","quarter_seconds_remaining","total_home_score","total_away_score","desc"]
    rows=data.select(cols).filter(data["game_id"].is_in(list(ids))).sort(["game_id","play_id"]).to_dicts()
    out=defaultdict(list)
    for r in rows:
        if any(r[k] is None for k in ("qtr","total_home_score","total_away_score")): continue
        out[r["game_id"]].append(Play(str(r["play_id"]),int(r["qtr"]),r["quarter_seconds_remaining"],
                                    int(r["total_home_score"]),int(r["total_away_score"]),r["desc"] or ""))
    return out

def cfb_plays(client,season,games):
    out=defaultdict(list)
    by_week=defaultdict(list)
    for g in games: by_week[g.season_type,g.week].append(g)
    for (typ,week),group in by_week.items():
        raw=client.get("cfbd","plays",{"year":season,"week":week,"seasonType":typ,"classification":"fbs"})
        if not isinstance(raw,list): raise ApiError("CFBD plays schema unexpected")
        wanted={g.game_id:g for g in group}
        per_game=defaultdict(list)
        for r in raw:
            if str(r.get("gameId")) in wanted: per_game[str(r["gameId"])].append(r)
        for gid,rows in per_game.items():
            g=wanted[gid]
            if any(r.get("driveNumber") is None or r.get("playNumber") is None for r in rows):
                # API order is not a safe substitute for a missing sequence.
                continue
            for r in sorted(rows,key=lambda r:(r["driveNumber"],r["playNumber"])):
                c=r.get("clock") or {}
                s=c["minutes"]*60+c["seconds"] if c.get("minutes") is not None and c.get("seconds") is not None else None
                if r.get("offenseScore") is None or r.get("defenseScore") is None: continue
                if norm(r["offense"])==norm(g.home): h,a=r["offenseScore"],r["defenseScore"]
                elif norm(r["offense"])==norm(g.away): h,a=r["defenseScore"],r["offenseScore"]
                else: continue
                out[gid].append(Play(str(r["id"]),r["period"],s,h,a,r.get("playText") or ""))
    return out

def outcome(market,line,score):
    h,a=score
    delta=h-a+line if market=="spreads" else h+a-line
    return ("WIN" if delta>0 else "LOSS" if delta<0 else "PUSH"),delta

def classify(before,after):
    return {("WIN","LOSS"):"win_to_loss",("LOSS","WIN"):"loss_to_win",
            ("WIN","PUSH"):"win_to_push",("PUSH","WIN"):"push_to_win",
            ("LOSS","PUSH"):"loss_to_push",("PUSH","LOSS"):"push_to_loss"}[(before,after)]

def timeline(game,plays):
    if not plays: raise ValueError("missing_play_by_play")
    if len({p.id for p in plays})!=len(plays): raise ValueError("duplicate_play_ids")
    if any(p.period<b.period for b,p in zip(plays,plays[1:])): raise ValueError("period_order")
    if (plays[-1].home,plays[-1].away)!=(game.final_home,game.final_away): raise ValueError("final_score_mismatch")
    q4=[p for p in plays if p.period==4 and p.seconds is not None]
    if not q4 or max(p.seconds for p in q4)<120 or min(p.seconds for p in q4)>120:
        raise ValueError("incomplete_fourth_quarter_clock_coverage")
    if any(p.seconds>prev.seconds for prev,p in zip(q4,q4[1:])): raise ValueError("fourth_quarter_clock_reversed")
    if not any(p.period<=2 for p in plays): raise ValueError("missing_first_half")
    prior=(0,0); changes=[]; half=None; at_two=None; uncertain_two=False
    for i,p in enumerate(plays):
        now=(p.home,p.away)
        if now[0]<prior[0] or now[1]<prior[1]: raise ValueError("score_decreased")
        if p.period<=2: half=now
        if p.period<4 or (p.period==4 and p.seconds is not None and p.seconds>120): at_two=now
        if now!=prior:
            if p.period>=4 and p.seconds is None and p.period==4: raise ValueError("scoring_clock_missing")
            # The recorded clock is typically play start. If a play starts
            # before 2:00 but next event is inside, it may straddle the boundary.
            next_play=plays[i+1] if i+1<len(plays) else None
            boundary=(p.period==4 and p.seconds is not None and p.seconds>120
                      and next_play is not None and next_play.period==4
                      and next_play.seconds is not None and next_play.seconds<=120)
            if boundary: uncertain_two=True
            if p.period>4 or (p.period==4 and p.seconds is not None and p.seconds<=120) or boundary:
                changes.append((p,prior,now,"OT" if p.period>4 else "BOUNDARY_REVIEW" if boundary else "Q4"))
        prior=now
    if at_two is None: raise ValueError("missing_two_minute_baseline")
    if game.half_home is not None and game.half_away is not None and half!=(game.half_home,game.half_away):
        raise ValueError("halftime_score_mismatch")
    return half,None if uncertain_two else at_two,changes

EVENT_FIELDS=["sport","game_id","season","week","kickoff_utc","home","away","book","market","line","reference_line",
              "snapshot_utc","snapshot_age_minutes","period","clock_seconds","window","play_id","play_text","halftime_score",
              "score_at_2min","score_before","score_after","final_score","outcome_before","outcome_after","final_outcome",
              "classification","losing_side","winning_side","final_margin","final_reversal","reversal_count"]
def scorestr(score): return f"{score[0]}-{score[1]}" if score is not None else ""
def detect(game,plays,lines):
    half,at_two,changes=timeline(game,plays)
    refs=reference_lines(lines)
    events=[]
    for line in lines:
        market=line["market"]; val=float(line["line"])
        final,margin=outcome(market,val,(game.final_home,game.final_away))
        relevant=[]
        for p,prior,now,window in changes:
            a,_=outcome(market,val,prior); b,_=outcome(market,val,now)
            if a!=b: relevant.append((p,prior,now,window,a,b))
        for i,(p,prior,now,window,a,b) in enumerate(relevant):
            first,second=(game.home,game.away) if market=="spreads" else ("Over","Under")
            loser=first if a=="WIN" or b=="LOSS" else second
            winner=first if b=="WIN" else second if b=="LOSS" else ""
            events.append(dict(**{k:line[k] for k in ("sport","game_id","season","week","kickoff_utc","home","away","book","market","line","snapshot_utc","snapshot_age_minutes")},
                reference_line=int(line["book"]==refs[market]["book"]),period=p.period,clock_seconds=p.seconds,window=window,
                play_id=p.id,play_text=p.text,halftime_score=scorestr(half),score_at_2min=scorestr(at_two),
                score_before=scorestr(prior),score_after=scorestr(now),final_score=scorestr((game.final_home,game.final_away)),
                outcome_before=a,outcome_after=b,final_outcome=final,classification=classify(a,b),losing_side=loser,
                winning_side=winner,final_margin=margin,final_reversal=int(i==len(relevant)-1 and b==final),
                reversal_count=len(relevant)))
    return events,half,at_two

QA_FIELDS=["sport","game_id","season","week","kickoff_utc","home","away","completed","status","detail",
           "spread_books","total_books","halftime_score","score_at_2min","final_score","event_count","last_odds_attempt_utc","checked_utc"]
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--start",type=date.fromisoformat)
    parser.add_argument("--end",type=date.fromisoformat)
    parser.add_argument("--season",type=int)
    parser.add_argument("--sport",choices=["NFL","CFB","both"],default="both")
    parser.add_argument("--max-credits",type=int,default=1500)
    parser.add_argument("--force-retry",action="store_true")
    parser.add_argument("--data-dir",type=Path,default=ROOT/"Data")
    args=parser.parse_args()
    now=datetime.now(UTC); today=now.astimezone(ET).date()
    start=args.start or today-timedelta(days=3); end=args.end or today
    if start>end or (end-start).days>370: parser.error("invalid date range")
    seasons=[args.season] if args.season else sorted({d.year-(d.month<=2) for d in (start,end)})
    client=Client(args.max_credits); aliases=cfb_aliases(); data=args.data_dir
    lines=defaultdict(list); events=defaultdict(list); qa={}
    for r in read_csv(data/"closing_lines.csv"): lines[r["sport"],r["game_id"]].append(r)
    for r in read_csv(data/"bad_beat_events.csv"): events[r["sport"],r["game_id"]].append(r)
    for r in read_csv(data/"game_quality.csv"): qa[r["sport"],r["game_id"]]=r
    errors=[]
    for season in seasons:
        for sport in ("NFL","CFB") if args.sport=="both" else (args.sport,):
            try:
                games=nfl_games(season,start,end) if sport=="NFL" else cfbd_games(client,season,start,end)
            except Exception as e:
                errors.append(f"{sport} schedule: {type(e).__name__}: {str(e) if isinstance(e,ApiError) else 'see source schema'}"); continue
            games=[g for g in games if g.kickoff<now-timedelta(minutes=5)]
            final=[g for g in games if g.completed]
            try:
                pbp=nfl_plays(season,{g.game_id for g in final}) if sport=="NFL" and final else cfb_plays(client,season,final) if final else {}
            except Exception as e:
                errors.append(f"{sport} play-by-play: {type(e).__name__}: {str(e) if isinstance(e,ApiError) else 'see source schema'}")
                pbp={}
            for g in sorted(games,key=lambda g:g.kickoff,reverse=True):
                k=g.key; previous=qa.get(k,{})
                last=previous.get("last_odds_attempt_utc","")
                # Historical requests are immutable; incomplete games retry at most
                # every 2 hours unless explicitly forced.
                if len(reference_lines(lines[k]))<2 and (args.force_retry or not last or now-dt(last)>timedelta(hours=2)):
                    last=iso(now)
                    lines[k], error=collect_lines(client,g,aliases,lines[k])
                    if error:
                        errors.append(f"{sport} {g.game_id} closing: {error}")
                        if "ceiling" in error: last=previous.get("last_odds_attempt_utc","")
                refs=reference_lines(lines[k])
                status="waiting_final"; detail=""; half=""; two=""
                if g.completed:
                    if len(refs)<2: status="missing_closing_market"; detail=",".join(m for m in MARKETS if m not in refs)
                    else: status="ready"
                    if refs:
                        try:
                            detected,h,t=detect(g,pbp.get(g.game_id,[]),lines[k])
                            events[k]=detected; half=scorestr(h); two=scorestr(t)
                            if any(float(r["snapshot_age_minutes"])>15 for r in refs.values()):
                                status="stale_closing_snapshot" if status=="ready" else status
                            if any(r["window"]=="BOUNDARY_REVIEW" for r in detected):
                                detail=(detail+"; " if detail else "")+"2:00 boundary review"
                        except ValueError as e:
                            status="play_by_play_review"; detail=str(e)
                            # Preserve previous validated events if a source transiently fails.
                    elif not refs: status="missing_closing_market"
                qa[k]=dict(sport=sport,game_id=g.game_id,season=season,week=g.week,kickoff_utc=iso(g.kickoff),
                           home=g.home,away=g.away,completed=int(g.completed),status=status,detail=detail,
                           spread_books=sum(r["market"]=="spreads" for r in lines[k]),total_books=sum(r["market"]=="totals" for r in lines[k]),
                           halftime_score=half,score_at_2min=two,final_score=scorestr((g.final_home,g.final_away)) if g.completed else "",
                           event_count=len(events[k]),last_odds_attempt_utc=last,checked_utc=iso(now))
    all_lines=[r for group in lines.values() for r in group]
    all_events=[r for group in events.values() for r in group]
    all_lines.sort(key=lambda r:(r["kickoff_utc"],r["sport"],r["game_id"],r["book"],r["market"]))
    all_events.sort(key=lambda r:(r["kickoff_utc"],r["sport"],r["game_id"],r["book"],r["market"],int(r["period"]),str(r["play_id"])))
    write_csv(data/"closing_lines.csv",all_lines,LINE_FIELDS)
    write_csv(data/"bad_beat_events.csv",all_events,EVENT_FIELDS)
    write_csv(data/"game_quality.csv",sorted(qa.values(),key=lambda r:r["kickoff_utc"]),QA_FIELDS)
    latest=[r for r in all_events if str(r["reference_line"])=="1" and str(r["final_reversal"])=="1" and r["window"]=="Q4"
            and qa[r["sport"],r["game_id"]]["status"]=="ready"
            and start<=dt(r["kickoff_utc"]).astimezone(ET).date()<=end]
    write_csv(data/"latest_bad_beats.csv",latest,EVENT_FIELDS)
    summary={"start":str(start),"end":str(end),"credits_estimated":client.credits,"games_tracked":len(qa),
             "closing_lines":len(all_lines),"events":len(all_events),"latest_events":len(latest),"errors":errors}
    (data/"run_summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2))
    return 1 if errors else 0

if __name__=="__main__": raise SystemExit(main())
