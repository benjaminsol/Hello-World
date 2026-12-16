"""Instagram collector via the official Instagram Graph API "Business Discovery".

What it needs (all free):
  * Your own Instagram professional account (Business or Creator) linked to a Facebook Page
  * A Meta developer app with instagram_basic + pages_show_list (+ instagram_manage_insights)
  * IG_USER_ID (your IG professional account id) and IG_ACCESS_TOKEN (long-lived user token)

What it can do: read public profile stats and recent posts (caption, like and comment
counts, permalink, timestamp, and view counts where Meta exposes them) for other
Business/Creator accounts by username. It cannot search for "top creators" on its own,
so you give it a list of usernames (creators/instagram.txt). Personal accounts are not
visible through the API.
"""
from __future__ import annotations

import os
import statistics
import sys

import requests

from .store import Post

GRAPH = "https://graph.facebook.com/v21.0"
MEDIA_FIELDS = "id,caption,like_count,comments_count,media_type,media_product_type,permalink,timestamp,view_count"


def _creds() -> tuple[str, str]:
    uid, tok = os.environ.get("IG_USER_ID"), os.environ.get("IG_ACCESS_TOKEN")
    if not (uid and tok):
        sys.exit("Set IG_USER_ID and IG_ACCESS_TOKEN (see SCRIPTBOT.md -> Instagram setup).")
    return uid, tok


def _discover(uid: str, tok: str, username: str, limit: int, with_views: bool) -> dict:
    fields = MEDIA_FIELDS if with_views else MEDIA_FIELDS.replace(",view_count", "")
    q = (f"business_discovery.username({username})"
         f"{{username,followers_count,media_count,media.limit({limit}){{{fields}}}}}")
    r = requests.get(f"{GRAPH}/{uid}", params={"fields": q, "access_token": tok}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(r.text[:300])
    return r.json()["business_discovery"]


def collect(usernames: list[str], posts_per_creator: int = 50, log=print) -> list[Post]:
    uid, tok = _creds()
    posts: list[Post] = []
    for n, raw in enumerate(usernames, 1):
        user = raw.strip().lstrip("@")
        if not user or user.startswith("#"):
            continue
        try:
            try:
                bd = _discover(uid, tok, user, posts_per_creator, with_views=True)
            except RuntimeError:  # older API versions / some media reject view_count
                bd = _discover(uid, tok, user, posts_per_creator, with_views=False)
        except RuntimeError as e:
            log(f"  skip @{user}: {e}")
            continue
        media = bd.get("media", {}).get("data", [])
        likes = [m.get("like_count", 0) or 0 for m in media]
        median = statistics.median(likes) if likes else 0
        for m in media:
            cap = m.get("caption", "") or ""
            posts.append(Post(
                platform="instagram", creator=bd["username"], post_id=m["id"],
                url=m.get("permalink", ""), followers=bd.get("followers_count", 0),
                title=cap.split("\n", 1)[0][:150], caption=cap[:1500],
                views=m.get("view_count", 0) or 0, likes=m.get("like_count", 0) or 0,
                comments=m.get("comments_count", 0) or 0,
                posted_at=(m.get("timestamp") or "")[:10], source="instagram-business-discovery",
                extra={"media_type": m.get("media_product_type") or m.get("media_type"),
                       "creator_median_likes": median},
            ))
        log(f"  [{n}/{len(usernames)}] @{bd['username']}: {len(media)} posts")
    return posts
