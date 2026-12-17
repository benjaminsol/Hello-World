"""Shared data shapes and on-disk storage (one JSON line per post)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

PLATFORMS = ("youtube", "tiktok", "instagram", "facebook")


@dataclass
class Post:
    platform: str
    creator: str                 # handle or channel name
    post_id: str                 # platform id, or the URL when imported by hand
    url: str = ""
    followers: int = 0           # creator's followers/subscribers when collected
    title: str = ""              # title, or first line of the caption
    caption: str = ""            # description / caption text
    hook: str = ""               # first spoken or on-screen line, if known
    transcript: str = ""         # optional; only from sources you are allowed to use
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    duration_s: float = 0.0
    posted_at: str = ""          # ISO date
    source: str = ""             # where the row came from (api name or "manual")
    extra: dict = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.platform}:{self.post_id}"

    @classmethod
    def from_dict(cls, d: dict) -> "Post":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})


class Store:
    """data/posts.jsonl, de-duplicated by platform + post id (newest write wins)."""

    def __init__(self, data_dir: Path):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.posts_path = self.dir / "posts.jsonl"

    def load(self) -> list[Post]:
        if not self.posts_path.exists():
            return []
        posts: dict[str, Post] = {}
        for line in self.posts_path.read_text().splitlines():
            if line.strip():
                p = Post.from_dict(json.loads(line))
                posts[p.key] = p
        return list(posts.values())

    def add(self, new: list[Post]) -> int:
        merged = {p.key: p for p in self.load()}
        for p in new:
            merged[p.key] = p
        with self.posts_path.open("w") as f:
            for p in merged.values():
                f.write(json.dumps(asdict(p), ensure_ascii=False) + "\n")
        return len(new)

    def write_json(self, name: str, obj) -> Path:
        path = self.dir / name
        path.write_text(json.dumps(obj, indent=2, ensure_ascii=False))
        return path

    def read_json(self, name: str):
        path = self.dir / name
        return json.loads(path.read_text()) if path.exists() else None
