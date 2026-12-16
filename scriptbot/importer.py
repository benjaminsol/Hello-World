"""Import posts from a CSV: for TikTok and Facebook (no open official API for other
creators' posts), or exports from a licensed analytics tool for any platform.

Columns (header row required; only platform, creator and url or post_id are mandatory):
platform, creator, followers, url, post_id, title, caption, hook, transcript,
views, likes, comments, shares, duration_s, posted_at
"""
from __future__ import annotations

import csv
from pathlib import Path

from .store import PLATFORMS, Post

INT_COLS = ("followers", "views", "likes", "comments", "shares")


def _num(v: str) -> int:
    v = (v or "").strip().lower().replace(",", "")
    if not v:
        return 0
    mult = 1
    if v[-1] in "kmb":
        mult = {"k": 1_000, "m": 1_000_000, "b": 1_000_000_000}[v[-1]]
        v = v[:-1]
    try:
        return int(float(v) * mult)
    except ValueError:
        return 0


def import_csv(path: Path, source: str = "manual") -> list[Post]:
    posts = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for i, row in enumerate(csv.DictReader(f), 2):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            plat = row.get("platform", "").lower()
            if plat not in PLATFORMS:
                raise ValueError(f"{path}:{i}: platform must be one of {PLATFORMS}, got {plat!r}")
            pid = row.get("post_id") or row.get("url")
            if not (row.get("creator") and pid):
                raise ValueError(f"{path}:{i}: needs creator and url or post_id")
            p = Post(platform=plat, creator=row["creator"].lstrip("@"), post_id=pid,
                     url=row.get("url", ""), title=row.get("title", ""),
                     caption=row.get("caption", ""), hook=row.get("hook", ""),
                     transcript=row.get("transcript", ""), posted_at=row.get("posted_at", ""),
                     source=row.get("source") or source)
            for c in INT_COLS:
                setattr(p, c, _num(row.get(c, "")))
            try:
                p.duration_s = float(row.get("duration_s") or 0)
            except ValueError:
                pass
            posts.append(p)
    return posts
