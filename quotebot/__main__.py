"""Quote video bot.

Examples:
  python -m quotebot make                       # random quote, random landscape clip, YouTube Shorts
  python -m quotebot make --platform all        # same quote, one video per platform
  python -m quotebot make --count 5 --music music/
  python -m quotebot make --quote "Stay curious." --author "Me" --query "ocean sunset"
  python -m quotebot make --clips my_clips/ --platform youtube,tiktok
  python -m quotebot quotes                     # list the quote library
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from datetime import datetime
from pathlib import Path

from . import render, sources

PKG = Path(__file__).parent
DEFAULT_QUERIES = [
    "mountains", "mountain lake", "ocean waves", "sunset sky", "forest aerial",
    "waterfall", "desert dunes", "misty valley", "clouds timelapse", "snowy peaks",
    "northern lights", "coastline aerial", "rolling hills", "starry night sky",
]


def load_quotes(path: Path) -> list[dict]:
    """Accepts a plain list, or the {"quotes": [...]} library format with work/themes fields."""
    data = json.loads(path.read_text())
    items = data["quotes"] if isinstance(data, dict) else data
    out = []
    for q in items:
        q = dict(q)
        q.setdefault("source", q.get("work") or "")
        q.setdefault("tags", q.get("themes") or [])
        q.setdefault("author", "")
        out.append(q)
    return out


def load_state(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text())
    return {"used_quotes": [], "used_clips": [], "videos": []}


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40]


def post_text(q: dict, clip: sources.Clip, music: Path | None, plat: render.Platform) -> str:
    """Ready-to-paste title/caption for the platform."""
    quote_line = f"\u201c{q['text']}\u201d"
    by = f"\u2014 {q['author']}" + (f", {q['source']}" if q.get("source") else "") if q.get("author") else ""
    tags = " ".join(f"#{t}" for t in (q.get("tags") or [])[:3])
    hashtags = f"#quotes #motivation #inspiration {tags} {plat.hashtags}".split()
    credit = f"{clip.credit or 'Footage: own library'} {clip.page_url}".strip()
    lines = [f"PLATFORM: {plat.label}", ""]
    if plat.label.startswith("YouTube"):
        title = f"{quote_line} \u2014 {q['author']}" if q.get("author") else quote_line
        if len(title) > 95:
            title = f"{q['author'] or 'A quote'} on {(q.get('tags') or ['life'])[0]}"
        if plat.hashtags and plat.hashtags not in title:
            title = f"{title} {plat.hashtags}"[:100]
        lines += [f"TITLE: {title}", "", "DESCRIPTION:"]
    else:
        lines += ["CAPTION:"]
    lines += [quote_line, by, "", " ".join(dict.fromkeys(hashtags)), "", "Credits:", credit]
    if music:
        lines.append(f"Music: {music.stem}")
    return "\n".join(lines) + "\n"


def parse_platforms(value: str) -> list[str]:
    names = [n.strip().lower() for n in value.split(",") if n.strip()]
    if names == ["all"]:
        return list(render.PLATFORMS)
    out = []
    for n in names:
        n = render.ALIASES.get(n, n)
        if n not in render.PLATFORMS:
            raise SystemExit(f"Unknown platform '{n}'. Choose from: all, {', '.join(render.PLATFORMS)}")
        out.append(n)
    return out


def cmd_make(a) -> int:
    rng = random.Random(a.seed)
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    state_path = out_dir / "state.json"
    state = load_state(state_path)
    quotes = load_quotes(Path(a.quotes))
    srcs = sources.build_sources(a.clips)
    if not srcs:
        print("No footage source. Set PEXELS_API_KEY and/or PIXABAY_API_KEY, or pass --clips <folder>.",
              file=sys.stderr)
        return 2

    platforms = parse_platforms(a.format or a.platform)
    # One clip per orientation, so a quote looks the same everywhere it's posted
    # while each platform still gets footage shot for its shape.
    groups: dict[str, list[str]] = {}
    for name in platforms:
        W, H = render.PLATFORMS[name].size
        groups.setdefault("landscape" if W > H else "portrait", []).append(name)
    style = render.Style(quote_font=a.font, author_font=a.author_font, dim=a.dim)

    for i in range(a.count):
        if a.quote:
            q = {"id": slug(a.quote), "text": a.quote, "author": a.author or "", "tags": []}
        else:
            fresh = [q for q in quotes if q["id"] not in state["used_quotes"]] or quotes
            q = rng.choice(fresh)
        query = a.query or rng.choice(DEFAULT_QUERIES)
        music = sources.pick_music(a.music, rng)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        print(f"[{i+1}/{a.count}] {q['author'] or 'quote'}: {q['text'][:50]}... ({query})")
        for orientation, names in groups.items():
            plats = [render.PLATFORMS[n] for n in names]
            target = max((p.size for p in plats), key=lambda s: s[0] * s[1])
            longest = a.duration or max(p.duration for p in plats)
            clip = sources.find_clip(srcs, query, orientation, target, longest * 0.5,
                                     set(state["used_clips"]), rng)
            clip_path = sources.download(clip, Path(a.cache))
            state["used_clips"].append(clip.key)
            for name in names:
                plat = render.PLATFORMS[name]
                out = out_dir / f"{stamp}_{slug(q['author'] or 'quote')}_{q['id'][:24]}_{name}.mp4"
                render.render(clip_path, q["text"], q.get("author", ""), out, platform=name,
                              duration=a.duration, music=music, music_volume=a.music_volume, style=style)
                out.with_suffix(".txt").write_text(post_text(q, clip, music, plat))
                state["videos"].append({"file": out.name, "platform": name, "quote": q["id"],
                                        "clip": clip.key, "credit": clip.credit, "page": clip.page_url,
                                        "music": str(music) if music else None, "made": stamp})
                print(f"    {plat.label:<16} -> {out}  (clip {clip.key})")
        state["used_quotes"].append(q["id"])
        state_path.write_text(json.dumps(state, indent=2))
    return 0


def cmd_quotes(a) -> int:
    for q in load_quotes(Path(a.quotes)):
        print(f"{q['id']:<22} {q['author']:<22} {q['text']}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="quotebot", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--quotes", default=str(PKG / "quotes.json"), help="quote library JSON")
    sub = p.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("make", help="render one or more videos")
    m.add_argument("--count", type=int, default=1)
    m.add_argument("--platform", default="youtube-shorts",
                   help="comma list or 'all': " + ", ".join(render.PLATFORMS))
    m.add_argument("--format", help=argparse.SUPPRESS)  # old name, kept working (shorts/landscape)
    m.add_argument("--duration", type=float, help="seconds (default: per platform)")
    m.add_argument("--query", help="footage search, e.g. 'mountain sunrise' (default: random landscape)")
    m.add_argument("--quote", help="use this quote instead of the library")
    m.add_argument("--author", help="author for --quote")
    m.add_argument("--clips", help="folder of your own clips to use as a source")
    m.add_argument("--music", help="audio file, or folder to pick a track from")
    m.add_argument("--music-volume", type=float, default=0.6)
    m.add_argument("--font", help="font file for the quote")
    m.add_argument("--author-font", help="font file for the author line")
    m.add_argument("--dim", type=float, default=0.35, help="darken footage behind text, 0-1")
    m.add_argument("--out", default="output")
    m.add_argument("--cache", default=".cache/clips")
    m.add_argument("--seed", type=int)
    m.set_defaults(func=cmd_make)

    ql = sub.add_parser("quotes", help="list the quote library")
    ql.set_defaults(func=cmd_quotes)

    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
