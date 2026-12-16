"""Royalty free footage and music sources.

Pexels and Pixabay both offer free APIs whose content can be used commercially
(including on monetized YouTube) without attribution. Each needs a free API key:
  PEXELS_API_KEY   -> https://www.pexels.com/api/
  PIXABAY_API_KEY  -> https://pixabay.com/api/docs/
A local folder of clips also works, with no key at all.
"""
from __future__ import annotations

import os
import random
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import requests

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac"}


@dataclass
class Clip:
    provider: str
    id: str
    url: str | None          # remote download URL (None for local files)
    path: Path | None = None  # local path once downloaded
    width: int = 0
    height: int = 0
    duration: float = 0.0
    credit: str = ""
    page_url: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.provider}:{self.id}"


def _pick_file(files: list[dict], target_w: int, target_h: int) -> dict | None:
    """Choose the smallest rendition that still covers the target frame."""
    usable = [f for f in files if f.get("width") and f.get("height") and f.get("link")]
    if not usable:
        return None
    def covers(f):
        w, h = f["width"], f["height"]
        scale = max(target_w / w, target_h / h)
        return scale <= 1.05
    covering = [f for f in usable if covers(f)]
    pool = covering or usable
    pool.sort(key=lambda f: f["width"] * f["height"], reverse=not covering)
    return pool[0]


class PexelsSource:
    name = "pexels"

    def __init__(self, api_key: str):
        self.s = requests.Session()
        self.s.headers["Authorization"] = api_key

    def search(self, query: str, orientation: str, target: tuple[int, int], min_dur: float) -> list[Clip]:
        r = self.s.get(
            "https://api.pexels.com/videos/search",
            params={"query": query, "orientation": orientation, "per_page": 40},
            timeout=30,
        )
        r.raise_for_status()
        out = []
        for v in r.json().get("videos", []):
            if v.get("duration", 0) < min_dur:
                continue
            f = _pick_file(v.get("video_files", []), *target)
            if not f:
                continue
            out.append(Clip(
                provider=self.name, id=str(v["id"]), url=f["link"],
                width=f["width"], height=f["height"], duration=float(v["duration"]),
                credit=f"Video by {v.get('user', {}).get('name', 'unknown')} on Pexels",
                page_url=v.get("url", ""),
            ))
        return out


class PixabaySource:
    name = "pixabay"

    def __init__(self, api_key: str):
        self.key = api_key

    def search(self, query: str, orientation: str, target: tuple[int, int], min_dur: float) -> list[Clip]:
        r = requests.get(
            "https://pixabay.com/api/videos/",
            params={"key": self.key, "q": query, "video_type": "film", "per_page": 50, "safesearch": "true"},
            timeout=30,
        )
        r.raise_for_status()
        out = []
        for v in r.json().get("hits", []):
            if v.get("duration", 0) < min_dur:
                continue
            # Pixabay has no orientation filter. Landscape footage still works for
            # Shorts because it gets center cropped.
            files = [dict(link=f.get("url"), width=f.get("width"), height=f.get("height"))
                     for f in v.get("videos", {}).values() if f.get("url")]
            f = _pick_file(files, *target)
            if not f:
                continue
            out.append(Clip(
                provider=self.name, id=str(v["id"]), url=f["link"],
                width=f["width"], height=f["height"], duration=float(v["duration"]),
                credit=f"Video by {v.get('user', 'unknown')} on Pixabay",
                page_url=v.get("pageURL", ""),
            ))
        return out


class LocalSource:
    name = "local"

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def search(self, query: str, orientation: str, target, min_dur) -> list[Clip]:
        files = [p for p in sorted(self.folder.rglob("*")) if p.suffix.lower() in VIDEO_EXTS]
        words = [w for w in re.split(r"\W+", query.lower()) if w]
        matching = [p for p in files if any(w in p.stem.lower() for w in words)] if words else []
        clips = []
        for p in (matching or files):
            w, h = _probe_size(p)
            clips.append(Clip(provider=self.name, id=p.name, url=None, path=p, width=w, height=h))
        # Prefer clips already in the right shape; fall back to cropping any clip.
        want_portrait = orientation == "portrait"
        shaped = [c for c in clips if c.width and (c.height > c.width) == want_portrait]
        return shaped or clips


def _probe_size(path: Path) -> tuple[int, int]:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True, check=True)
        w, h = r.stdout.strip().split(",")[:2]
        return int(w), int(h)
    except Exception:
        return 0, 0


def build_sources(local_dir: str | None) -> list:
    sources = []
    if os.environ.get("PEXELS_API_KEY"):
        sources.append(PexelsSource(os.environ["PEXELS_API_KEY"]))
    if os.environ.get("PIXABAY_API_KEY"):
        sources.append(PixabaySource(os.environ["PIXABAY_API_KEY"]))
    if local_dir and Path(local_dir).is_dir():
        sources.append(LocalSource(Path(local_dir)))
    return sources


def find_clip(sources, query: str, orientation: str, target, min_dur: float, used: set[str],
              rng: random.Random) -> Clip:
    candidates: list[Clip] = []
    errors = []
    for src in sources:
        try:
            candidates += src.search(query, orientation, target, min_dur)
        except Exception as e:  # keep going with other sources
            errors.append(f"{src.name}: {e}")
    if not candidates:
        msg = f"No clips found for '{query}'."
        if errors:
            msg += " Errors: " + "; ".join(errors)
        raise RuntimeError(msg)
    fresh = [c for c in candidates if c.key not in used]
    return rng.choice(fresh or candidates)


def download(clip: Clip, cache_dir: Path) -> Path:
    if clip.path:
        return clip.path
    cache_dir.mkdir(parents=True, exist_ok=True)
    dest = cache_dir / f"{clip.provider}_{clip.id}_{clip.width}x{clip.height}.mp4"
    if not dest.exists() or dest.stat().st_size == 0:
        tmp = dest.with_suffix(".part")
        with requests.get(clip.url, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(tmp, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
        tmp.rename(dest)
    clip.path = dest
    return dest


def pick_music(music: str | None, rng: random.Random) -> Path | None:
    """`music` may be a single audio file or a folder to pick from at random."""
    if not music:
        return None
    p = Path(music)
    if p.is_file():
        return p
    if p.is_dir():
        tracks = [t for t in sorted(p.rglob("*")) if t.suffix.lower() in AUDIO_EXTS]
        return rng.choice(tracks) if tracks else None
    raise FileNotFoundError(f"Music not found: {music}")
