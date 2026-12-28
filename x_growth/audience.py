"""Read-only follower geography. Publish totals only, never profile data."""
import argparse
import json
import os
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

API = "https://api.x.com/2"
HANDLE = "btbanalytics1"
OUT = Path("docs/x-analytics/audience.json")
MAX_READS = 2000
# State-only timezone classification is deliberately conservative for split states.
STATES = {
    "AL":"Alabama","AK":"Alaska","AZ":"Arizona","AR":"Arkansas","CA":"California",
    "CO":"Colorado","CT":"Connecticut","DE":"Delaware","DC":"District of Columbia",
    "FL":"Florida","GA":"Georgia","HI":"Hawaii","ID":"Idaho","IL":"Illinois",
    "IN":"Indiana","IA":"Iowa","KS":"Kansas","KY":"Kentucky","LA":"Louisiana",
    "ME":"Maine","MD":"Maryland","MA":"Massachusetts","MI":"Michigan","MN":"Minnesota",
    "MS":"Mississippi","MO":"Missouri","MT":"Montana","NE":"Nebraska","NV":"Nevada",
    "NH":"New Hampshire","NJ":"New Jersey","NM":"New Mexico","NY":"New York",
    "NC":"North Carolina","ND":"North Dakota","OH":"Ohio","OK":"Oklahoma","OR":"Oregon",
    "PA":"Pennsylvania","RI":"Rhode Island","SC":"South Carolina","SD":"South Dakota",
    "TN":"Tennessee","TX":"Texas","UT":"Utah","VT":"Vermont","VA":"Virginia",
    "WA":"Washington","WV":"West Virginia","WI":"Wisconsin","WY":"Wyoming",
}
ZONES = {}
for zone, states in {
    "Eastern":"CT DE DC GA ME MD MA NH NJ NY NC OH PA RI SC VT VA WV",
    "Central":"AL AR IL IA LA MN MS MO OK WI",
    "Mountain":"CO MT NM UT WY",
    "Arizona":"AZ",
    "Pacific":"CA WA",
    "Hawaii":"HI",
}.items():
    ZONES.update({s:zone for s in states.split()})
# Known major cities / metro names with timezone for split states. Bare ambiguous
# cities must be supplied with an explicit state (e.g. Portland, Springfield).
CITY_ROWS = """
new york|NY|Eastern|New York City|nyc;manhattan;brooklyn;queens;bronx;new york city
buffalo|NY|Eastern|Buffalo|
boston|MA|Eastern|Boston|
philadelphia|PA|Eastern|Philadelphia|philly
pittsburgh|PA|Eastern|Pittsburgh|
baltimore|MD|Eastern|Baltimore|
washington|DC|Eastern|Washington DC|washington dc;d.c.;dc
atlanta|GA|Eastern|Atlanta|atl
miami|FL|Eastern|Miami|south beach;fort lauderdale
orlando|FL|Eastern|Orlando|
tampa|FL|Eastern|Tampa Bay|tampa bay;st petersburg
jacksonville|FL|Eastern|Jacksonville|
tallahassee|FL|Eastern|Tallahassee|
pensacola|FL|Central|Pensacola|
charlotte|NC|Eastern|Charlotte|
raleigh|NC|Eastern|Raleigh|
detroit|MI|Eastern|Detroit|
grand rapids|MI|Eastern|Grand Rapids|
cleveland|OH|Eastern|Cleveland|
cincinnati|OH|Eastern|Cincinnati|
columbus|OH|Eastern|Columbus|
indianapolis|IN|Eastern|Indianapolis|indy
gary|IN|Central|Chicago|
louisville|KY|Eastern|Louisville|
lexington|KY|Eastern|Lexington|
nashville|TN|Central|Nashville|
memphis|TN|Central|Memphis|
knoxville|TN|Eastern|Knoxville|
chattanooga|TN|Eastern|Chattanooga|
chicago|IL|Central|Chicago|chicagoland
milwaukee|WI|Central|Milwaukee|
minneapolis|MN|Central|Minneapolis–St. Paul|twin cities;st paul;saint paul
des moines|IA|Central|Des Moines|
st louis|MO|Central|St. Louis|saint louis
kansas city|MO|Central|Kansas City|kc
kansas city|KS|Central|Kansas City|
wichita|KS|Central|Wichita|
omaha|NE|Central|Omaha|
lincoln|NE|Central|Lincoln|
fargo|ND|Central|Fargo|
sioux falls|SD|Central|Sioux Falls|
rapid city|SD|Mountain|Rapid City|
oklahoma city|OK|Central|Oklahoma City|okc
tulsa|OK|Central|Tulsa|
dallas|TX|Central|Dallas–Fort Worth|dfw;fort worth
houston|TX|Central|Houston|
austin|TX|Central|Austin|
san antonio|TX|Central|San Antonio|
el paso|TX|Mountain|El Paso|
new orleans|LA|Central|New Orleans|nola
baton rouge|LA|Central|Baton Rouge|
denver|CO|Mountain|Denver|
colorado springs|CO|Mountain|Colorado Springs|
salt lake city|UT|Mountain|Salt Lake City|slc
albuquerque|NM|Mountain|Albuquerque|
boise|ID|Mountain|Boise|
coeur d alene|ID|Pacific|Coeur d'Alene|
phoenix|AZ|Arizona|Phoenix|phx;scottsdale;tempe;mesa;chandler;gilbert;glendale
tucson|AZ|Arizona|Tucson|
las vegas|NV|Pacific|Las Vegas|vegas;henderson
reno|NV|Pacific|Reno|
los angeles|CA|Pacific|Los Angeles|l.a.;hollywood;anaheim;long beach
san diego|CA|Pacific|San Diego|
san francisco|CA|Pacific|San Francisco Bay Area|sf bay area;san jose;oakland;bay area
sacramento|CA|Pacific|Sacramento|
fresno|CA|Pacific|Fresno|
seattle|WA|Pacific|Seattle|
spokane|WA|Pacific|Spokane|
portland|OR|Pacific|Portland|
portland|ME|Eastern|Portland|
eugene|OR|Pacific|Eugene|
anchorage|AK|Alaska|Anchorage|
honolulu|HI|Hawaii|Honolulu|
""".strip()
COUNTRIES = {
    "canada":"Canada","uk":"United Kingdom","united kingdom":"United Kingdom",
    "england":"United Kingdom","scotland":"United Kingdom","wales":"United Kingdom",
    "northern ireland":"United Kingdom","australia":"Australia","new zealand":"New Zealand",
    "ireland":"Ireland","germany":"Germany","france":"France","spain":"Spain","italy":"Italy",
    "mexico":"Mexico","india":"India","china":"China","japan":"Japan","south korea":"South Korea",
    "brazil":"Brazil","argentina":"Argentina","colombia":"Colombia","south africa":"South Africa",
    "nigeria":"Nigeria","kenya":"Kenya","netherlands":"Netherlands","sweden":"Sweden",
    "norway":"Norway","denmark":"Denmark","finland":"Finland","poland":"Poland",
    "philippines":"Philippines","indonesia":"Indonesia","singapore":"Singapore",
    "pakistan":"Pakistan","bangladesh":"Bangladesh","portugal":"Portugal",
    "israel":"Israel","uae":"United Arab Emirates","united arab emirates":"United Arab Emirates",
    "puerto rico":"Puerto Rico","dominican republic":"Dominican Republic",
}
# Clear foreign cities; ambiguous names such as London require country.
FOREIGN = {"toronto":"Canada","vancouver bc":"Canada","montreal":"Canada",
           "sydney australia":"Australia","melbourne australia":"Australia",
           "dublin ireland":"Ireland"}
US = {"usa","us","united states","united states of america","u s a","u s","america"}
BARE_AMBIGUOUS = {"washington","portland","columbus","jacksonville","lexington",
                  "austin","lincoln","glendale","mesa","kansas city","dc","sf",
                  "georgia","la","ca","st petersburg","bay area","kc"}
def norm(s):
    s = unicodedata.normalize("NFKD", s.casefold())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+"," ",s).strip()

CITY = {}
for row in CITY_ROWS.splitlines():
    name,state,zone,metro,aliases=row.split("|")
    for alias in [name]+[a for a in aliases.split(";") if a]:
        CITY.setdefault(norm(alias),[]).append((state,zone,metro))
STATE_NAMES = {norm(v):k for k,v in STATES.items()}

def classify(location):
    """Return country, state, zone, major metro; None means unclear."""
    raw = (location or "").strip()
    if not raw: return (None,)*4
    normalized = norm(raw)
    if not normalized or len(raw)>100: return (None,)*4
    if normalized in US: return ("United States",None,None,None)
    if normalized in COUNTRIES: return (COUNTRIES[normalized],None,None,None)
    if normalized in FOREIGN: return (FOREIGN[normalized],None,None,None)
    if normalized in {"earth","worldwide","world","the internet","everywhere","home","unknown","n a","online"}: return (None,)*4
    # Only infer a country from a clean trailing explicit country after delimiter.
    pieces = [norm(x) for x in re.split(r"[,|/;]",raw) if norm(x)]
    explicit_us = len(pieces)>1 and pieces[-1] in US
    if len(pieces)>1 and pieces[-1] in COUNTRIES:
        return (COUNTRIES[pieces[-1]],None,None,None)
    if explicit_us: pieces.pop()
    # Multi-location claims cannot be reliably pinned to a single time zone.
    if len(pieces)>2 or (len(pieces)>1 and any(p in US for p in pieces)): return (None,)*4
    cleaned = " ".join(pieces)
    state = None
    city = None
    if len(pieces)==2:
        city,last=pieces
        state = STATE_NAMES.get(last) or (last.upper() if last.upper() in STATES else None)
        if state is None: return ("United States",None,None,None) if explicit_us else (None,)*4
        # Conflicting recognized city/state combinations should not silently resolve.
        if city in CITY and not any(s==state for s,_,_ in CITY[city]): return (None,)*4
    elif len(pieces)==1:
        p=pieces[0]
        if p in STATE_NAMES and (p not in BARE_AMBIGUOUS or explicit_us):
            state=STATE_NAMES[p]
        elif p.upper() in STATES and (explicit_us or (raw.strip()==p.upper() and p.upper() not in {"CA","LA","IN","OR","ME","OK","HI","ID","MA","PA","MD","CO","DE","WA","GA"})):
            state=p.upper()
        else:
            # Accept city followed by a state name/abbreviation even without comma.
            for suffix, st in sorted({**STATE_NAMES,**{k.lower():k for k in STATES}}.items(),key=lambda x:-len(x[0])):
                if p.endswith(" "+suffix):
                    candidate=p[:-len(suffix)-1]
                    if candidate in CITY and any(s==st for s,_,_ in CITY[candidate]):
                        city,state=candidate,st
                        break
            if state is None:
                # A trailing uppercase state code after a city is common. Avoid
                # guessing from ordinary short words, or from contradictory cities.
                m=re.fullmatch(r"([A-Za-z][A-Za-z .-]{1,45}) ([A-Z]{2})", raw)
                if m and m[2] in STATES and m[2] not in {"IN","OR","ME","OK","HI","ID","LA","CA","MA","PA","MD","CO","DE","WA","GA"} and norm(m[1]) not in CITY:
                    city,state=norm(m[1]),m[2]
            if state is None and p not in BARE_AMBIGUOUS and len(set(CITY.get(p,[])))==1:
                state,zone,metro=CITY[p][0]
                return ("United States",state,zone,metro)
            if state is None: return ("United States",None,None,None) if explicit_us else (None,)*4
    else: return ("United States",None,None,None) if explicit_us else (None,)*4
    matched=[(zone,metro) for st,zone,metro in CITY.get(city or "",[]) if st==state]
    if len(set(matched))==1:
        zone,metro=matched[0]
        return ("United States",state,zone,metro)
    return ("United States",state,ZONES.get(state),None)

def counts(c):
    return dict(sorted(c.items(), key=lambda x:(-x[1],x[0])))

def summarize(rows):
    country, state, zone, metro = Counter(),Counter(),Counter(),Counter()
    blank=0
    for r in rows:
        loc=r.get("location")
        if not (loc or "").strip(): blank+=1
        c,s,z,m=classify(loc)
        country[c or "Unknown"]+=1
        if c=="United States":
            state[STATES.get(s,"Unknown U.S. state")]+=1
            zone[z or "Unknown U.S. zone"]+=1
            if m: metro[m]+=1
    # Aggregate only, omit tiny metro groups rather than reveal individuals.
    top_metros=counts(Counter({m:n for m,n in metro.items() if n>=3}))
    return {"countries":counts(country),"states":counts(state),"timezones":counts(zone),
            "metros":top_metros,"metro_classified":sum(metro.values()),
            "unknown_country":country["Unknown"],"blank_locations":blank}

class Client:
    def __init__(self, mode):
        import requests
        self.session=requests.Session()
        self.session.headers["User-Agent"]="BTB-X-Audience-Insights"
        self.mode=mode
        if mode=="oauth1":
            from requests_oauthlib import OAuth1
            keys=("X_API_KEY","X_API_SECRET","X_ACCESS_TOKEN","X_ACCESS_TOKEN_SECRET")
            if not all(os.getenv(k) for k in keys): raise RuntimeError("Required OAuth1 secrets missing")
            self.session.auth=OAuth1(*(os.environ[k] for k in keys))
        else:
            token=os.getenv("X_BEARER_TOKEN")
            if not token: raise RuntimeError("X bearer token missing")
            self.session.headers["Authorization"]="Bearer "+token
    def get(self,path,params):
        try:
            r=self.session.get(API+"/"+path,params=params,timeout=45)
        except Exception:
            raise RuntimeError("X network request failed") from None
        if r.status_code!=200: raise RuntimeError(f"X HTTP {r.status_code} on {path.split('/')[0]}")
        try:
            d=r.json()
        except ValueError:
            raise RuntimeError("Invalid X response") from None
        if not isinstance(d,dict) or d.get("errors"):
            raise RuntimeError("X returned API errors; no partial snapshot published")
        return d

def collect(client, cap, now):
    if not 1<=cap<=MAX_READS: raise ValueError("Invalid follower cap")
    if client.mode=="oauth1":
        user=client.get("users/me",{"user.fields":"public_metrics"}).get("data",{})
    else:
        user=client.get("users/by/username/"+HANDLE,{"user.fields":"public_metrics"}).get("data",{})
    if str(user.get("username","")).lower()!=HANDLE or not user.get("id"):
        raise RuntimeError("Authenticated account does not match BTB")
    reported=user.get("public_metrics",{}).get("followers_count")
    rows,seen,tokens=[],set(),set()
    token=None; reads=0
    while reads<cap:
        args={"max_results":min(1000,cap-reads),"user.fields":"location"}
        if token: args["pagination_token"]=token
        page=client.get("users/"+user["id"]+"/followers",args)
        records=page.get("data") or []
        if not isinstance(records,list) or len(records)>args["max_results"]:
            raise RuntimeError("Unexpected follower response size")
        reads+=len(records)
        for r in records:
            uid=r.get("id")
            if not uid: raise RuntimeError("Follower response missing ID")
            if uid not in seen:
                seen.add(uid); rows.append({"location":r.get("location")})
        token=page.get("meta",{}).get("next_token")
        if not token: break
        if token in tokens or not records: raise RuntimeError("Unexpected pagination")
        tokens.add(token)
    if not rows and isinstance(reported,int) and reported>0:
        raise RuntimeError("No followers returned despite positive reported count")
    return {"at":now.isoformat(),"auth":client.mode,"reported_followers":reported,
            "scanned":len(rows),"reads":reads,"complete":not bool(token),
            "cap":cap,**summarize(rows)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--auth",choices=["oauth1","bearer"],default="oauth1")
    p.add_argument("--max-followers",type=int,default=MAX_READS)
    p.add_argument("--out",type=Path,default=OUT)
    a=p.parse_args()
    now=datetime.now(timezone.utc).replace(microsecond=0)
    previous=json.loads(a.out.read_text()) if a.out.exists() else {"schema":1,"history":[]}
    snapshot=collect(Client(a.auth),a.max_followers,now)
    history=[s for s in previous.get("history",[]) if s.get("at","")[:7]!=now.strftime("%Y-%m")]+[snapshot]
    out={"schema":1,"handle":HANDLE,"history":history[-24:]}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    tmp=a.out.with_suffix(".tmp")
    tmp.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(a.out)
    print(f"Follower scan: {snapshot['scanned']} unique, {snapshot['reads']} reads, complete={snapshot['complete']}. Aggregate only.")
if __name__=="__main__":
    main()
