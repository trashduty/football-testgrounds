"""Collect a bounded public X sample for the BTB growth audit."""

import csv
import json
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


API = "https://api.x.com/2"
BTB = "btbanalytics1"
SEEDS = (
    BTB, "MitchMossRadio", "VSiNLive", "CFB900", "CFB_Depth",
    "UnabatedSports", "BudElliott3", "ESPN_BillC", "Covers",
    "PatrickE_Vegas", "PFF_College", "EvanMiya", "totally_t_bomb",
    "kenpomeroy", "KFordRatings", "SumerSports", "benjfawkes",
)
QUERIES = {
    "nfl": 'NFL ("line move" OR "key number" OR "closing line" OR "opening line")',
    "cfb": '(CFB OR CFP OR "college football") (spread OR "power ratings")',
    "cbb": '(CBB OR "college basketball") (KenPom OR EvanMiya OR Torvik OR "point spread")',
    "pricing": '("fair odds" OR "closing line value" OR "line shopping") (betting OR sportsbook)',
}
POST_FIELDS = "author_id,created_at,conversation_id,referenced_tweets,public_metrics,attachments,entities"
METRICS = (
    "impression_count", "like_count", "reply_count", "retweet_count",
    "quote_count", "bookmark_count",
)


def get(token, path, **params):
    request = Request(
        f"{API}/{path}?{urlencode(params)}",
        headers={"Authorization": f"Bearer {token}", "User-Agent": "BTB-X-Audit"},
    )
    try:
        with urlopen(request, timeout=25) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"X API returned HTTP {exc.code} for /{path}") from None


def add_posts(posts, users, payload, source):
    users.update({user["id"]: user for user in payload.get("includes", {}).get("users", [])})
    for post in payload.get("data", []):
        entry = posts.setdefault(post["id"], {"post": post, "sources": set()})
        entry["sources"].add(source)


def post_rows(posts, users, media, captured, include_text):
    for post_id, entry in posts.items():
        post = entry["post"]
        username = users.get(post.get("author_id"), {}).get("username", "")
        refs = {ref["type"]: ref["id"] for ref in post.get("referenced_tweets", [])}
        kind = next((kind for kind in ("retweeted", "replied_to", "quoted") if kind in refs), "original")
        metrics = post.get("public_metrics", {})
        row = {
            "post_id": post_id,
            "username": username,
            "url": f"https://x.com/i/web/status/{post_id}",
            "author_id": post.get("author_id"),
            "created_at_utc": post.get("created_at"),
            "captured_at_utc": captured,
            "kind": kind,
            "conversation_id": post.get("conversation_id"),
            "parent_post_id": refs.get("replied_to", ""),
            "quoted_post_id": refs.get("quoted", ""),
            "media_types": "|".join(
                media.get(key, "unknown")
                for key in post.get("attachments", {}).get("media_keys", [])
            ),
            "link_count": len(post.get("entities", {}).get("urls", [])),
            "sources": "|".join(sorted(entry["sources"])),
            **{metric: metrics.get(metric) for metric in METRICS},
        }
        if include_text:
            row["text"] = post.get("note_tweet", {}).get("text", post.get("text", ""))
        yield row


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def collect(token, output, include_text=False):
    users, posts, media, discovery = {}, {}, {}, []
    sampled, gaps = set(), []
    captured = datetime.now(timezone.utc).isoformat(timespec="seconds")
    fields = {
        "tweet.fields": POST_FIELDS + (",note_tweet" if include_text else ""),
        "expansions": "author_id,attachments.media_keys",
        "user.fields": "username,public_metrics",
        "media.fields": "type",
    }

    def fetch_posts(path, source, **params):
        payload = get(token, path, **fields, **params)
        add_posts(posts, users, payload, source)
        media.update({item["media_key"]: item["type"] for item in payload.get("includes", {}).get("media", [])})
        return payload.get("data", [])

    output.mkdir(parents=True, exist_ok=True)
    try:
        lookup = get(token, "users/by", usernames=",".join(SEEDS), **{"user.fields": "username,public_metrics"})
        users.update({user["id"]: user for user in lookup.get("data", [])})
        by_name = {user["username"].casefold(): user["id"] for user in users.values()}
        shortlist = [by_name[name.casefold()] for name in SEEDS if name.casefold() in by_name]
        gaps.extend(f"Seed handle unavailable: @{name}" for name in SEEDS if name.casefold() not in by_name)

        for topic, query in QUERIES.items():
            matches = fetch_posts(
                "tweets/search/recent", f"discovery:{topic}",
                query=f"({query}) lang:en -is:retweet", max_results=40,
            )
            discovery.append(matches)

        by_topic = [
            Counter(post["author_id"] for post in matches if post.get("author_id"))
            for matches in discovery
        ]
        selected = set(shortlist)
        for rank in range(10):
            for counts in by_topic:
                candidates = counts.most_common(rank + 1)
                if len(candidates) > rank and len(shortlist) < 25:
                    user_id = candidates[rank][0]
                    if user_id not in selected and user_id in users:
                        selected.add(user_id)
                        shortlist.append(user_id)

        start = datetime.now(timezone.utc) - timedelta(days=60)
        for user_id in shortlist:
            try:
                fetch_posts(
                    f"users/{user_id}/tweets", "timeline",
                    exclude="retweets", max_results=30,
                    start_time=start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                )
                sampled.add(user_id)
            except RuntimeError as exc:
                if "HTTP 403 " not in str(exc) and "HTTP 404 " not in str(exc):
                    raise
                gaps.append(f"Timeline unavailable for @{users[user_id]['username']}: {exc}")

        for topic, matches in zip(QUERIES, discovery):
            roots = [
                post for post in matches
                if post["id"] == post.get("conversation_id")
                and post.get("public_metrics", {}).get("reply_count", 0)
            ]
            if roots:
                root = max(roots, key=lambda post: post["public_metrics"]["reply_count"])
                fetch_posts(
                    "tweets/search/recent", f"thread:{topic}",
                    query=f"conversation_id:{root['id']} is:reply", max_results=20,
                )
    except RuntimeError as exc:
        gaps.append(str(exc))
        raise
    finally:
        write_csv(output / "posts.csv", list(post_rows(posts, users, media, captured, include_text)))
        rows = [
            {
                "user_id": user_id,
                "username": user["username"],
                "followers": user.get("public_metrics", {}).get("followers_count"),
                "timeline_sampled": user_id in sampled,
            }
            for user_id, user in users.items()
        ]
        write_csv(output / "accounts.csv", rows)
        (output / "sample.json").write_text(
            json.dumps({
                "captured_at_utc": captured,
                "btb_handle": BTB,
                "unique_posts": len(posts),
                "timeline_accounts": len(sampled),
                "discovery_queries": QUERIES,
                "gaps": gaps,
            }, indent=2) + "\n",
            encoding="utf-8",
        )
    if not posts or not sampled:
        raise RuntimeError("Pilot did not collect posts and account timelines.")


if __name__ == "__main__":
    token = os.environ.get("X_BEARER_TOKEN")
    if not token:
        sys.exit("X_BEARER_TOKEN is missing.")
    collect(token, Path("x-audit-export"), include_text="--include-text" in sys.argv)
