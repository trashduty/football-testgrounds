"""Incremental public X analytics for BTB. No posting, no secret in site files."""
import argparse
import csv
import json
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zipfile import ZipFile
from io import StringIO

from x_growth.history import row as classify, iso, HANDLE, METRICS

ROOT = Path("docs/x-analytics")
API = "https://api.x.com/2"
COLUMNS = ["id", "created", "kind", "format", "observed", *METRICS,
           "video_view_count", "excerpt", "snapshots"]
# Snapshot observation windows, NOT exact anniversary readings.
WINDOWS = {"24h": (24, 48), "72h": (72, 96), "7d": (168, 192), "30d": (720, 744)}
SNAP_KEYS = ["observed", *METRICS]

def dt(s): return datetime.fromisoformat(s.replace("Z", "+00:00"))
def age_hours(p, at): return (at - dt(p["created"])).total_seconds() / 3600
def observed_age(p): return age_hours(p, dt(p["observed"]))
def number(s): return int(s) if s not in (None, "") else None

def encode(p): return [p.get(k) for k in COLUMNS]
def decode(data): return {r[0]: dict(zip(data["columns"], r)) for r in data["posts"]}

def window(p, now):
    age = age_hours(p, now)
    return next((name for name, (lo, hi) in WINDOWS.items() if lo <= age < hi), None)

def capture(p, now):
    name = window(p, now)
    if name and p.get("impression_count") is not None:
        snapshots = p.setdefault("snapshots", {})
        # Keep the earliest valid observation in each named window.
        if name not in snapshots:
            snapshots[name] = [p["observed"], *[p.get(k) for k in METRICS]]

def seed(archive, out):
    with ZipFile(archive) as z:
        report = json.loads(z.read("summary.json"))
        rows = list(csv.DictReader(StringIO(z.read("posts.csv").decode("utf-8"))))
    posts = {}
    for r in rows:
        created = dt(r["created_at_utc"])
        # The archive stores age at capture (rounded to .001 day), not a row-level datetime.
        # Approximate observation is for maturity labeling only; never seed anniversary snapshots.
        observed = created + timedelta(days=float(r["age_days"]))
        p = dict(id=r["post_id"], created=r["created_at_utc"], kind=r["kind"],
                 format=r["format"], observed=iso(observed),
                 **{k:number(r.get(k)) for k in METRICS},
                 video_view_count=number(r.get("video_view_count")),
                 excerpt="", snapshots={})
        posts[p["id"]] = p
    if len(posts) != 2135 or sum(p["impression_count"] for p in posts.values()) != 1828320:
        raise ValueError("Historical archive does not match verified baseline.")
    data = {
        "schema":1, "handle":HANDLE, "columns":COLUMNS, "snapshot_columns":SNAP_KEYS,
        "seed": {"start":report["start_time"], "end":report["end_time"],
                 "captured":report["captured_at"], "posts":len(posts), "status":report["status"],
                 "warnings":report.get("api_warnings", []),
                 "original_quote":report["original_and_quote_posts"]},
        "coverage_through":report["end_time"], "pending":None,
        "last_run":{"at":report["captured_at"],"status":"Imported historical archive",
                    "read_count":0,"new":0,"refreshed":0,"warnings":[]},
        "posts":[encode(p) for p in sorted(posts.values(), key=lambda p:p["created"])]
    }
    save(data, out)
    return data

def save(data, out):
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"))+"\n", encoding="utf-8")
    tmp.replace(out)

class APIClient:
    def __init__(self, token):
        self.token = token
        self.fields_key = "tweet.fields"
        self.fields = "created_at,public_metrics,referenced_tweets,attachments,entities"
    def get(self, path, params):
        params = {**params, self.fields_key:self.fields,
                  "expansions":"attachments.media_keys","media.fields":"type,public_metrics"}
        req = Request(f"{API}/{path}?{urlencode(params)}",
                      headers={"Authorization":"Bearer "+self.token, "User-Agent":"BTB-X-Dashboard"})
        try:
            with urlopen(req, timeout=45) as res:
                return json.load(res)
        except HTTPError as exc:
            # Match the existing successful historical implementation, with alias fallback.
            if exc.code == 400 and self.fields_key == "tweet.fields":
                params.pop(self.fields_key)
                self.fields_key = "post.fields"
                self.fields = self.fields.replace("referenced_tweets", "referenced_posts")
                return self.get(path, params)
            raise RuntimeError(f"X API HTTP {exc.code} ({path})") from None
        except URLError:
            raise RuntimeError(f"X API network error ({path})") from None

def excerpt(post):
    return " ".join((post.get("text") or "").split())[:500]

def upsert(post, media, posts, now):
    if not post.get("id") or not post.get("created_at"):
        return 0, 0
    r = classify(post, media, now)
    if r is None: return 0, 0
    pid = r["post_id"]
    old = posts.get(pid)
    if old and r["impression_count"] is None:
        # Preserve prior metrics but retain newly available text for topic classification.
        if excerpt(post): old["excerpt"] = excerpt(post)
        return 0, 0
    p = dict(id=pid, created=r["created_at_utc"], kind=r["kind"], format=r["format"],
             observed=iso(now), **{k:r[k] for k in METRICS},
             video_view_count=r["video_view_count"],
             excerpt=excerpt(post),
             snapshots=dict(old.get("snapshots") or {}) if old else {})
    if old:
        if not p["excerpt"]: p["excerpt"] = old.get("excerpt", "")
        # Hydration failures can omit media metadata; keep existing known format.
        if p["format"] == "unknown media" and old["format"] != "unknown media":
            p["format"] = old["format"]
    capture(p, now)
    posts[pid] = p
    return (not bool(old)), bool(old)

def unpack(payload):
    data = payload.get("data") or []
    media = {m["media_key"]:m for m in payload.get("includes",{}).get("media",[])}
    errors = payload.get("errors") or []
    labels = Counter(str(e.get("title", "API warning"))[:80] for e in errors if isinstance(e,dict))
    warnings = [f"{count} × {name}" for name,count in labels.items()]
    return data, media, warnings

def due(p, now):
    if p.get("impression_count") is None:
        return age_hours(p, now) <= 744
    age = age_hours(p, now)
    # Exact nominal buckets are only recorded inside their real age windows.
    name = window(p, now)
    if name and not (p.get("snapshots") or {}).get(name):
        if (now - dt(p["observed"])).total_seconds() >= 20*3600: return True
    # Catch up after outages if a maturity refresh was missed.
    return (age >= 168 and age < 720 and observed_age(p) < 168) or (
        720 <= age < 840 and observed_age(p) < 720)

def collect(data, client, limit, now, backfill_topics=False):
    if not 10 <= limit <= 100: raise ValueError("Post-read cap must be 10–100.")
    posts = decode(data)
    used = new = refreshed = topic_backfill_reads = topic_backfilled = 0
    warnings = []
    fresh = set()
    status = "Updated"
    # Advance only after complete pagination. Persist cursor across budget-limited runs.
    scan = data.get("pending") or {"start":data["coverage_through"],
                                   "end":iso(now-timedelta(seconds=30)), "next_token":None}
    try:
        if dt(scan["end"]) > dt(scan["start"]):
            seen = set()
            while limit-used >= 10:
                args = {"query":f"from:{HANDLE} -is:retweet","start_time":scan["start"],
                        "end_time":scan["end"],"sort_order":"recency",
                        "max_results":min(100,limit-used)}
                if scan.get("next_token"): args["next_token"] = scan["next_token"]
                payload = client.get("tweets/search/all", args)
                rows, media, errs = unpack(payload)
                used += len(rows)
                warnings += errs
                if not rows and errs:
                    raise RuntimeError("X search returned errors without post data")
                for p in rows:
                    n,r = upsert(p,media,posts,now); new+=n; refreshed+=r; fresh.add(p["id"])
                tok = payload.get("meta",{}).get("next_token")
                if not tok:
                    data["coverage_through"] = scan["end"]
                    data["pending"] = None
                    break
                if tok in seen: raise RuntimeError("Repeated pagination token")
                seen.add(tok)
                scan["next_token"]=tok
                data["pending"]=scan
            else:
                data["pending"]=scan
                status="Read cap reached; discovery will resume"
        if data.get("pending") is not None: status="Discovery incomplete; will resume"
        # Prioritize actual milestone windows, then overdue maturity snapshots.
        candidates = [p for p in posts.values() if p["id"] not in fresh and due(p,now)]
        candidates.sort(key=lambda p:(window(p,now) is None, -age_hours(p,now)))
        for offset in range(0,min(len(candidates),limit-used),100):
            ids=[p["id"] for p in candidates[offset:offset+min(100,limit-used)]]
            if not ids: break
            # Count requested IDs conservatively even if an ID is deleted/unavailable.
            used+=len(ids)
            fresh.update(ids)
            payload=client.get("tweets", {"ids":",".join(ids)})
            rows,media,errs=unpack(payload); warnings+=errs
            for p in rows:
                n,r=upsert(p,media,posts,now); new+=n; refreshed+=r
            if not rows and errs: raise RuntimeError("X lookup returned errors without post data")
        # Optional text-only history hydration after all new and due metric reads.
        # Retain historical metrics and observation dates: text retrieval is not
        # a new age-matched measurement. Prioritize recent original/quote posts.
        if backfill_topics and data.get("pending") is None and limit > used:
            unavailable = set(data.get("topic_backfill_unavailable", []))
            missing = [p for p in posts.values() if not p.get("excerpt") and p["id"] not in unavailable and p["id"] not in fresh]
            missing.sort(key=lambda p:(p["kind"] != "reply",p["created"],p["id"]),reverse=True)
            ids = [p["id"] for p in missing[:limit-used]]
            if ids:
                used += len(ids)
                topic_backfill_reads += len(ids)
                payload = client.get("tweets", {"ids":",".join(ids)})
                rows, _, errs = unpack(payload)
                warnings += errs
                # The API accepted the request but may omit deleted/unavailable IDs.
                # Record those IDs so this optional backfill doesn't repeatedly bill
                # for them. HTTP/network failures are caught separately and retried.
                returned = set()
                for p in rows:
                    pid = p.get("id")
                    if pid not in ids: continue
                    returned.add(pid)
                    text = excerpt(p)
                    if text:
                        posts[pid]["excerpt"] = text
                        topic_backfilled += 1
                    else: unavailable.add(pid)
                # Missing IDs in partial responses need not consume budget every day.
                unavailable.update(set(ids)-returned)
                data["topic_backfill_unavailable"] = sorted(unavailable)
    except (RuntimeError, ValueError, KeyError, TypeError) as exc:
        warnings.append(str(exc) if isinstance(exc, RuntimeError) else f"Invalid API response ({type(exc).__name__})")
        status="Partial update; previous data preserved"
        # Expired pagination token can be resumed next run from the original window.
        # Do not silently skip a time range.
        if data.get("pending") and "HTTP 400" in str(exc):
            data["pending"]["next_token"]=None
    if warnings and status=="Updated": status="Updated with API warnings"
    data["last_run"]={"at":iso(now),"status":status,"read_count":used,"new":new,
                      "refreshed":refreshed,"warnings":list(dict.fromkeys(warnings)),
                      "read_cap":limit,"topic_backfill_reads":topic_backfill_reads,
                      "topic_backfilled":topic_backfilled}
    data["posts"]=[encode(p) for p in sorted(posts.values(), key=lambda p:(p["created"],p["id"]))]
    return data

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--data",type=Path,default=ROOT/"data.json")
    p.add_argument("--seed",type=Path)
    p.add_argument("--max-posts",type=int,default=100)
    p.add_argument("--backfill-topics",action="store_true",help="Use spare read budget to hydrate historical text")
    args=p.parse_args()
    if args.seed:
        seed(args.seed,args.data); return
    token=os.environ.get("X_BEARER_TOKEN")
    if not token: sys.exit("X_BEARER_TOKEN is missing; no data changed.")
    data=json.loads(args.data.read_text(encoding="utf-8"))
    collect(data,APIClient(token),args.max_posts,datetime.now(timezone.utc).replace(microsecond=0),backfill_topics=args.backfill_topics)
    save(data,args.data)
    run=data["last_run"]
    summary=f"{run['status']}: {run['new']} new, {run['refreshed']} refreshed, {run['read_count']} / {run['read_cap']} post reads. Total unique: {len(data['posts'])}. Historical topic text: {run['topic_backfilled']} / {run['topic_backfill_reads']} reads."
    print(summary)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as f: f.write("## BTB X analytics\n\n"+summary+"\n")
    if run["status"].startswith("Partial"): sys.exit(1)

if __name__=="__main__": main()
