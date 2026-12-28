"""Daily read-only count of BTB's followers; no follower-list requests."""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

HANDLE = "btbanalytics1"
ROOT = Path("docs/x-analytics")
AZ = ZoneInfo("America/Phoenix")

def local_day(at):
    return datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone(AZ).date().isoformat()

def merge(history, point):
    """Retain one measured count per AZ date; first successful snapshot wins."""
    if type(point.get("followers")) is not int or point["followers"] < 0:
        raise ValueError("Invalid follower count")
    if point.get("date") != local_day(point["at"]):
        raise ValueError("Snapshot date does not match Arizona observation time")
    by_day = {p["date"]:p for p in history}
    by_day.setdefault(point["date"], point)
    return sorted(by_day.values(), key=lambda p:p["date"])

def bootstrap(path, geo_path):
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("schema") != 1 or data.get("handle") != HANDLE or not isinstance(data.get("history"), list):
            raise ValueError("Existing follower history has an invalid schema")
    else:
        data = {"schema":1,"handle":HANDLE,"timezone":"America/Phoenix","history":[]}
    if geo_path.exists():
        geo = json.loads(geo_path.read_text(encoding="utf-8"))
        if geo.get("handle") == HANDLE:
            for row in geo.get("history", []):
                count = row.get("reported_followers")
                if type(count) is int and count >= 0:
                    point = {"date":local_day(row["at"]),"at":row["at"],"followers":count,"source":"geography account lookup"}
                    data["history"] = merge(data["history"],point)
    return data

def get_count(token):
    url = "https://api.x.com/2/users/by/username/" + HANDLE + "?" + urlencode({"user.fields":"public_metrics"})
    req = Request(url, headers={"Authorization":"Bearer "+token,"User-Agent":"BTB-X-Follower-History"})
    try:
        with urlopen(req, timeout=30) as response:
            payload = json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"X account lookup HTTP {exc.code}") from None
    except (URLError, TimeoutError, ValueError):
        raise RuntimeError("X account lookup failed") from None
    if not isinstance(payload,dict) or payload.get("errors"):
        raise RuntimeError("X account lookup returned errors")
    user = payload.get("data") or {}
    if str(user.get("username","")).lower() != HANDLE or not user.get("id"):
        raise RuntimeError("Account lookup did not validate as BTB")
    count = (user.get("public_metrics") or {}).get("followers_count")
    if type(count) is not int or count < 0:
        raise RuntimeError("X did not provide a valid follower count")
    return count

def save(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
    tmp.replace(path)

def collect(path, geo_path, now, lookup):
    data = bootstrap(path, geo_path)
    local = now.astimezone(AZ).date().isoformat()
    if any(p["date"] == local for p in data["history"]):
        save(path,data)
        return "Already measured today; no account read needed."
    count = lookup()
    at = now.isoformat()
    data["history"] = merge(data["history"],{"date":local,"at":at,"followers":count,"source":"daily account lookup"})
    save(path,data)
    return f"Recorded {count:,} total followers for {local} (one account lookup)."

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=ROOT/"follower-history.json")
    p.add_argument("--geo", type=Path, default=ROOT/"audience.json")
    opts = p.parse_args()
    def lookup():
        token = os.environ.get("X_BEARER_TOKEN")
        if not token: raise RuntimeError("X_BEARER_TOKEN is missing")
        return get_count(token)
    try:
        print(collect(opts.out, opts.geo, datetime.now(timezone.utc).replace(microsecond=0),lookup))
    except (RuntimeError,ValueError,OSError) as error:
        # Keep all existing measurements; never substitute a zero on failure.
        sys.exit(f"Follower count refresh failed: {type(error).__name__}: {error}")

if __name__ == "__main__": main()
