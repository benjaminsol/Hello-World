"""Viral-trend voiceover script bot.

  python -m scriptbot collect-youtube                 # top ~100 niche channels via YouTube Data API
  python -m scriptbot collect-instagram creators/instagram.txt
  python -m scriptbot import my_tiktok_posts.csv      # TikTok / Facebook / analytics exports
  python -m scriptbot analyze                         # find breakout patterns -> data/analysis.md
  python -m scriptbot write --platform tiktok --count 5
  python -m scriptbot status
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import analyze, collect_instagram, collect_youtube, importer, video, write
from .niches import BRANDS, NICHES
from .store import Store


def main(argv=None):
    ap = argparse.ArgumentParser(prog="scriptbot", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data", help="data folder (default: data/)")
    ap.add_argument("--niche", default="massage", choices=sorted(NICHES))
    sub = ap.add_subparsers(dest="cmd", required=True)

    y = sub.add_parser("collect-youtube", help="find top niche channels and their videos")
    y.add_argument("--max-creators", type=int, default=100)
    y.add_argument("--videos-per-creator", type=int, default=50)
    y.add_argument("--pages-per-query", type=int, default=1, help="each page = 100 quota units")

    i = sub.add_parser("collect-instagram", help="read public posts of listed Business/Creator accounts")
    i.add_argument("usernames_file", type=Path)
    i.add_argument("--posts-per-creator", type=int, default=50)

    m = sub.add_parser("import", help="import a CSV of posts (TikTok, Facebook, analytics exports)")
    m.add_argument("csv", type=Path, nargs="+")

    a = sub.add_parser("analyze", help="score posts and extract hook/structure/topic patterns")
    a.add_argument("--top", type=int, default=60, help="breakout posts to show Claude")
    a.add_argument("--platform", help="only analyse one platform")
    a.add_argument("--dry-run", action="store_true", help="save the prompt instead of calling Claude")

    w = sub.add_parser("write", help="write original voiceover scripts")
    w.add_argument("--platform", default="tiktok", choices=sorted(write.PLATFORM_LENGTH))
    w.add_argument("--count", type=int, default=5)
    w.add_argument("--length", type=int, help="seconds (default depends on platform)")
    w.add_argument("--topic", help="force a topic, e.g. 'tension headaches'")
    w.add_argument("--brand", default="transformational", choices=sorted(BRANDS) + ["none"],
                   help="technique every script promotes (default: transformational; 'none' for general scripts)")
    w.add_argument("--persona", help="who is speaking (default comes from the brand profile)")
    w.add_argument("--source", type=Path, help="write scripts from one piece of your own writing")
    w.add_argument("--dry-run", action="store_true")

    v = sub.add_parser("video", help="turn a script (.json) into a video")
    v.add_argument("script", type=Path, nargs="+", help="script .json file(s) from data/scripts/")
    v.add_argument("--voiceover", type=Path, help="your recorded voiceover (mp3/m4a/wav)")
    v.add_argument("--clips", help="folder of your own clips (name them 01_..., 02_... to set the order)")
    v.add_argument("--music", type=Path, help="background music file (royalty free)")
    v.add_argument("--music-volume", type=float, default=0.12)
    v.add_argument("--preview", action="store_true", help="show the line to read on screen (default without --voiceover)")
    v.add_argument("--clean", action="store_true", help="without a voiceover: silent video with no reading line")
    v.add_argument("--platform", choices=sorted(video.FORMATS), help="override the script's platform")
    v.add_argument("--out", type=Path, help="output file (single script only)")

    sub.add_parser("status", help="what's collected so far")

    args = ap.parse_args(argv)
    niche = NICHES[args.niche]
    store = Store(Path(args.data))

    if args.cmd == "collect-youtube":
        posts = collect_youtube.collect(niche["youtube_queries"], args.max_creators,
                                        args.videos_per_creator, args.pages_per_query)
        print(f"Saved {store.add(posts)} YouTube posts to {store.posts_path}")
    elif args.cmd == "collect-instagram":
        names = args.usernames_file.read_text().split()
        posts = collect_instagram.collect(names, args.posts_per_creator)
        print(f"Saved {store.add(posts)} Instagram posts to {store.posts_path}")
    elif args.cmd == "import":
        total = 0
        for path in args.csv:
            total += store.add(importer.import_csv(path))
        print(f"Imported {total} posts into {store.posts_path}")
    elif args.cmd == "analyze":
        posts = [p for p in store.load() if not args.platform or p.platform == args.platform]
        if not posts:
            sys.exit("No posts yet. Run collect-youtube, collect-instagram or import first.")
        result = analyze.run(posts, niche, store.dir, top_n=args.top, dry_run=args.dry_run)
        store.write_json("stats.json", result["stats"])
        if result["patterns"]:
            store.write_json("patterns.json", result["patterns"])
        (store.dir / "analysis.md").write_text(analyze.report_md(result))
        print(f"Wrote {store.dir / 'analysis.md'}" +
              (f" and the prompt to {store.dir / 'prompts/analyze_prompt.md'}" if args.dry_run else ""))
    elif args.cmd == "write":
        paths = write.run(patterns=store.read_json("patterns.json"), stats=store.read_json("stats.json"),
                          posts=store.load(), niche=niche, out_dir=store.dir, platform=args.platform,
                          count=args.count, length_s=args.length, topic=args.topic,
                          persona=args.persona, brand=BRANDS.get(args.brand), brand_key=args.brand,
                          source=args.source, dry_run=args.dry_run)
        print("\n".join(f"Wrote {p}" for p in paths))
    elif args.cmd == "video":
        for sp in args.script:
            video.make(sp, out=args.out if len(args.script) == 1 else None, voiceover=args.voiceover,
                       clips=args.clips, music=args.music, music_volume=args.music_volume,
                       preview=args.preview, platform=args.platform, clean=args.clean)
    elif args.cmd == "status":
        posts = store.load()
        from collections import Counter
        print(f"{len(posts)} posts")
        for plat, n in Counter(p.platform for p in posts).items():
            creators = len({p.creator for p in posts if p.platform == plat})
            print(f"  {plat}: {n} posts from {creators} creators")
        print("patterns.json:", "yes" if store.read_json("patterns.json") else "not yet (run analyze)")


if __name__ == "__main__":
    main()
