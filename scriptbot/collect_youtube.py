"""YouTube Data API v3 collector (official API, needs YOUTUBE_API_KEY).

Quota math (default 10,000 units/day): search.list = 100 units, every other call here
= 1 unit. Discovery runs a few searches; per-creator work uses the cheap uploads
playlist + videos.list, so 100 creators costs roughly 2,000-3,000 units.
"""
from __future__ import annotations

import os
import re
import statistics
import sys

import requests

from .store import Post

API = "https://www.googleapis.com/youtube/v3"


class YouTube:
    def __init__(self, api_key: str | None = None):
        self.key = api_key or os.environ.get("YOUTUBE_API_KEY")
        if not self.key:
            sys.exit("Set YOUTUBE_API_KEY (Google Cloud console -> enable YouTube Data API v3 -> create API key).")
        self.units = 0

    def _get(self, path: str, cost: int, **params) -> dict:
        params["key"] = self.key
        r = requests.get(f"{API}/{path}", params=params, timeout=30)
        self.units += cost
        if r.status_code != 200:
            raise RuntimeError(f"YouTube API {path} -> {r.status_code}: {r.text[:300]}")
        return r.json()

    def discover_channels(self, queries: list[str], pages_per_query: int = 1) -> set[str]:
        """Channel ids that rank for the niche's search terms (videos ordered by views)."""
        ids: set[str] = set()
        for q in queries:
            token = None
            for _ in range(pages_per_query):
                data = self._get("search", 100, part="snippet", q=q, type="video",
                                 order="viewCount", maxResults=50, relevanceLanguage="en",
                                 **({"pageToken": token} if token else {}))
                ids.update(i["snippet"]["channelId"] for i in data.get("items", []))
                token = data.get("nextPageToken")
                if not token:
                    break
        return ids

    def channels(self, ids: list[str]) -> list[dict]:
        out = []
        for i in range(0, len(ids), 50):
            data = self._get("channels", 1, part="snippet,statistics,contentDetails",
                             id=",".join(ids[i:i + 50]))
            out.extend(data.get("items", []))
        return out

    def recent_video_ids(self, uploads_playlist: str, n: int = 50) -> list[str]:
        data = self._get("playlistItems", 1, part="contentDetails",
                         playlistId=uploads_playlist, maxResults=min(n, 50))
        return [i["contentDetails"]["videoId"] for i in data.get("items", [])]

    def videos(self, ids: list[str]) -> list[dict]:
        out = []
        for i in range(0, len(ids), 50):
            data = self._get("videos", 1, part="snippet,statistics,contentDetails",
                             id=",".join(ids[i:i + 50]))
            out.extend(data.get("items", []))
        return out


def _iso_duration(s: str) -> float:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return 0.0
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def collect(queries: list[str], max_creators: int = 100, videos_per_creator: int = 50,
            pages_per_query: int = 1, log=print) -> list[Post]:
    yt = YouTube()
    log(f"Searching {len(queries)} niche terms for channels...")
    ids = sorted(yt.discover_channels(queries, pages_per_query))
    chans = [c for c in yt.channels(ids) if not c["statistics"].get("hiddenSubscriberCount")]
    chans.sort(key=lambda c: int(c["statistics"].get("subscriberCount", 0)), reverse=True)
    chans = chans[:max_creators]
    log(f"Found {len(ids)} channels, keeping the top {len(chans)} by subscribers.")

    posts: list[Post] = []
    for n, c in enumerate(chans, 1):
        name = c["snippet"]["title"]
        subs = int(c["statistics"].get("subscriberCount", 0))
        uploads = c["contentDetails"]["relatedPlaylists"]["uploads"]
        try:
            vids = yt.videos(yt.recent_video_ids(uploads, videos_per_creator))
        except RuntimeError as e:
            log(f"  skip {name}: {e}")
            continue
        views = [int(v["statistics"].get("viewCount", 0)) for v in vids]
        median = statistics.median(views) if views else 0
        for v in vids:
            st, sn = v["statistics"], v["snippet"]
            dur = _iso_duration(v["contentDetails"].get("duration", ""))
            posts.append(Post(
                platform="youtube", creator=name, post_id=v["id"],
                url=(f"https://www.youtube.com/shorts/{v['id']}" if dur <= 180
                     else f"https://www.youtube.com/watch?v={v['id']}"),
                followers=subs, title=sn.get("title", ""), caption=sn.get("description", "")[:1500],
                views=int(st.get("viewCount", 0)), likes=int(st.get("likeCount", 0)),
                comments=int(st.get("commentCount", 0)), duration_s=dur,
                posted_at=sn.get("publishedAt", "")[:10], source="youtube-data-api",
                extra={"creator_median_views": median, "tags": sn.get("tags", [])[:15]},
            ))
        log(f"  [{n}/{len(chans)}] {name}: {len(vids)} videos")
    log(f"YouTube quota used this run: ~{yt.units} units (daily default is 10,000).")
    return posts
