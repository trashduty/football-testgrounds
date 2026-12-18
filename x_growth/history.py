"""Read-only BTB X historical impressions audit using public X API fields."""
import argparse
import csv
import json
import math
import os
import statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

API = "https://api.x.com/2/tweets/search/all"
HANDLE = "btbanalytics1"
METRICS = ("impression_count", "like_count", "reply_count", "retweet_count", "quote_count", "bookmark_count")
ZONE = ZoneInfo("America/Phoenix")
OUT = Path("x-history-export")

def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def get(token, params):
    req = Request(API + "?" + urlencode(params), headers={
        "Authorization": "Bearer " + token, "User-Agent": "BTB-X-History"
    })
    try:
        with urlopen(req, timeout=45) as resp:
            return json.load(resp)
    except HTTPError as exc:
        raise RuntimeError(f"X API HTTP {exc.code}; inspect access/credits/rate limits in Developer Console.") from None
    except URLError:
        raise RuntimeError("X API network error.") from None

def integer(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None

def row(post, media, captured):
    refs = {r["type"] for r in (post.get("referenced_tweets") or post.get("referenced_posts") or [])}
    if "retweeted" in refs:
        return None
    kind = "reply" if "replied_to" in refs else "quote" if "quoted" in refs else "original"
    keys = post.get("attachments", {}).get("media_keys", [])
    types = [media.get(k, {}).get("type", "unknown") for k in keys]
    if "video" in types:
        fmt = "video"
    elif "animated_gif" in types:
        fmt = "GIF"
    elif "photo" in types:
        fmt = "image"
    elif keys:
        fmt = "unknown media"
    elif any(u.get("expanded_url", "").startswith(("http://", "https://"))
             and not u.get("expanded_url", "").startswith(("https://x.com/", "https://twitter.com/"))
             for u in post.get("entities", {}).get("urls", [])):
        fmt = "external link"
    else:
        fmt = "text / other"
    views = [integer(media.get(k, {}).get("public_metrics", {}).get("view_count"))
             for k in keys if media.get(k, {}).get("type") == "video"]
    metrics = post.get("public_metrics", {})
    created = datetime.fromisoformat(post["created_at"].replace("Z", "+00:00"))
    age_days = (captured - created).total_seconds() / 86400
    return {
        "post_id": post["id"], "url": f"https://x.com/{HANDLE}/status/{post['id']}",
        "created_at_utc": iso(created), "month_phoenix": created.astimezone(ZONE).strftime("%Y-%m"),
        "kind": kind, "format": fmt, "age_days": round(age_days, 3),
        **{m: integer(metrics.get(m, metrics.get("repost_count") if m == "retweet_count" else None)) for m in METRICS},
        "video_view_count": sum(views) if views and all(v is not None for v in views) else None,
    }

def stats(rows):
    values = [r["impression_count"] for r in rows if r["impression_count"] is not None]
    videos = [r["video_view_count"] for r in rows if r["video_view_count"] is not None]
    ordered = sorted(values)
    return {
        "posts": len(rows), "with_impressions": len(values), "missing_impressions": len(rows)-len(values),
        "total_impressions": sum(values) if values else None,
        "mean_impressions": round(statistics.mean(values), 2) if values else None,
        "median_impressions": statistics.median(values) if values else None,
        "p90_impressions": ordered[math.ceil(len(ordered)*.90)-1] if ordered else None,
        "video_posts_with_views": len(videos),
        "mean_video_views": round(statistics.mean(videos), 2) if videos else None,
    }

def write_csv(path, records):
    if not records:
        return
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)

def report(rows, metadata, output):
    output.mkdir(parents=True, exist_ok=True)
    rows.sort(key=lambda r: r["created_at_utc"])
    root = [r for r in rows if r["kind"] != "reply"]
    mature = [r for r in root if r["age_days"] >= 7]
    months, formats, kinds = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in root:
        months[r["month_phoenix"]].append(r)
    for r in mature:
        formats[r["format"]].append(r)
    for r in rows:
        kinds[r["kind"]].append(r)
    result = {
        **metadata,
        "earliest_post": rows[0]["created_at_utc"] if rows else None,
        "latest_post": rows[-1]["created_at_utc"] if rows else None,
        "all_authored_non_reposts": stats(rows),
        "original_and_quote_posts": stats(root),
        "original_and_quote_posts_age_7d_plus": stats(mature),
        "by_kind": {k: stats(v) for k, v in sorted(kinds.items())},
        "by_month_original_and_quote": {k: stats(v) for k, v in sorted(months.items())},
        "by_format_original_and_quote_age_7d_plus": {k: stats(v) for k, v in sorted(formats.items())},
    }
    write_csv(output / "posts.csv", rows)
    write_csv(output / "monthly.csv", [{"month": k, **v} for k,v in result["by_month_original_and_quote"].items()])
    write_csv(output / "formats.csv", [{"format": k, **v} for k,v in result["by_format_original_and_quote_age_7d_plus"].items()])
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    def line(label, s):
        mean = "N/A" if s["mean_impressions"] is None else f"{s['mean_impressions']:,.2f}"
        median = "N/A" if s["median_impressions"] is None else f"{s['median_impressions']:,.1f}"
        return f"| {label} | {s['posts']:,} | {s['with_impressions']:,} | {mean} | {median} |"
    lines = [
        "# BTB X historical impressions",
        f"Requested: {metadata['start_time']} to {metadata['end_time']} (UTC); snapshot: {metadata['captured_at']}.",
        f"Retrieval status: **{metadata['status']}**. Returned {metadata['returned_posts']:,} API posts. "
        f"Observed oldest/newest: {result['earliest_post']} / {result['latest_post']}.",
        "Public cumulative impressions, not unique viewers or organic-only impressions. Missing values excluded, zeros retained.",
        "Original and quote posts exclude replies and reposts. Format comparison excludes posts younger than seven days; this is not a fixed-age snapshot.",
        "", "| Group | Posts | With impressions | Mean | Median |", "|---|---:|---:|---:|---:|",
        line("All authored (excluding reposts)", result["all_authored_non_reposts"]),
        line("Original + quote", result["original_and_quote_posts"]),
        line("Original + quote, age ≥7d", result["original_and_quote_posts_age_7d_plus"]),
        *[line(k, s) for k,s in result["by_kind"].items()],
        "", "## Monthly original + quote posts", "| Month (Phoenix) | Posts | With impressions | Mean | Median |", "|---|---:|---:|---:|---:|",
        *[line(k,s) for k,s in result["by_month_original_and_quote"].items()],
        "", "## Format (original + quote, age ≥7d)", "| Format | Posts | With impressions | Mean | Median |", "|---|---:|---:|---:|---:|",
        *[line(k,s) for k,s in result["by_format_original_and_quote_age_7d_plus"].items()],
        "", "Video views, where returned, are separate from post impressions; see summary.json and posts.csv.",
        "A completed search covers the available public archive for the query, not deleted or unavailable posts. Partial retrieval is not a two-year account average.",
    ]
    lines.extend(["", "## API warnings", *[f"- {w}" for w in metadata.get("api_warnings", [])]])
    markdown = "\n".join(lines) + "\n"
    (output / "summary.md").write_text(markdown, encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(markdown)
    print(markdown)

def collect(token, limit, output=OUT, resume_from=None):
    captured = datetime.now(timezone.utc).replace(microsecond=0)
    end = captured - timedelta(seconds=30)
    local = end.astimezone(ZONE)
    try:
        start = local.replace(year=local.year-2)
    except ValueError:
        start = local.replace(year=local.year-2, day=28)
    params = {
        "query": f"from:{HANDLE} -is:retweet", "start_time": iso(start), "end_time": iso(end),
        "tweet.fields": "created_at,public_metrics,referenced_tweets,attachments,entities",
        "expansions": "attachments.media_keys", "media.fields": "type,public_metrics",
        "sort_order": "recency",
    }
    posts = {}
    returned = 0
    warnings = []
    original_start, original_end = params["start_time"], params["end_time"]
    if resume_from:
        previous = json.loads((resume_from / "summary.json").read_text(encoding="utf-8"))
        if previous["handle"] != HANDLE or not previous["earliest_post"]:
            raise RuntimeError("Invalid prior report for continuation.")
        original_start, original_end = previous["start_time"], previous["end_time"]
        params["start_time"] = original_start
        # Overlap the boundary by one second so same-timestamp posts are not lost.
        boundary = datetime.fromisoformat(previous["earliest_post"].replace("Z", "+00:00"))
        params["end_time"] = iso(boundary + timedelta(seconds=1))
        returned = previous["returned_posts"]
        warnings.append("Prior page reported API errors; available posts were preserved.")
        with (resume_from / "posts.csv").open(encoding="utf-8", newline="") as f:
            for record in csv.DictReader(f):
                for key in (*METRICS, "video_view_count"):
                    record[key] = int(record[key]) if record[key] != "" else None
                record["age_days"] = float(record["age_days"])
                posts[record["post_id"]] = record
    next_token = None
    tokens = set()
    status = "partial (unknown)"
    try:
        while limit - returned >= 10:
            page_params = {**params, "max_results": min(500, limit - returned)}
            if next_token:
                page_params["next_token"] = next_token
            try:
                payload = get(token, page_params)
            except RuntimeError as exc:
                # Support the newer post.fields spelling if the legacy fields are rejected.
                if "HTTP 400" not in str(exc) or "tweet.fields" not in page_params:
                    raise
                params["post.fields"] = params.pop("tweet.fields").replace("referenced_tweets", "referenced_posts")
                page_params["post.fields"] = params["post.fields"]
                del page_params["tweet.fields"]
                payload = get(token, page_params)
            data = payload.get("data") or []
            returned += len(data)
            media = {item["media_key"]: item for item in payload.get("includes", {}).get("media", [])}
            for post in data:
                record = row(post, media, captured)
                if record is not None:
                    posts[post["id"]] = record
            if payload.get("errors"):
                errors = payload["errors"]
                labels = sorted({str(e.get("title", "unspecified")).replace("\n", " ")[:120] +
                                 " [" + str(e.get("resource_type", "unspecified"))[:60] + "]"
                                 for e in errors if isinstance(e, dict)})
                warnings.append(f"Page returned {len(errors)} API warning(s): " + ", ".join(labels))
                if not data:
                    status = "partial (API returned errors and no posts)"
                    break
            next_token = payload.get("meta", {}).get("next_token")
            print(f"Retrieved {returned} posts; unique authored non-reposts: {len(posts)}", flush=True)
            if not next_token:
                status = "complete (archive pagination exhausted)" if not warnings else "complete pagination (API warnings; coverage not guaranteed)"
                break
            if next_token in tokens:
                status = "partial (repeated pagination token)"
                break
            tokens.add(next_token)
        else:
            status = "partial (post-read limit reached)"
    except RuntimeError as exc:
        status = f"partial ({exc})"
    finally:
        report(list(posts.values()), {
            "handle": HANDLE, "start_time": original_start, "end_time": original_end, "api_warnings": warnings,
            "captured_at": iso(captured), "status": status, "returned_posts": returned, "post_read_limit": limit,
        }, output)
    if not status.startswith("complete"):
        raise SystemExit(1)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--max-posts", type=int, choices=(2000, 5000, 10000), required=True)
    p.add_argument("--resume-from", type=Path)
    args = p.parse_args()
    token = os.environ.get("X_BEARER_TOKEN")
    if not token:
        raise SystemExit("X_BEARER_TOKEN is missing.")
    collect(token, args.max_posts, resume_from=args.resume_from)
