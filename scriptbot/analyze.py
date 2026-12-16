"""Find what makes the niche's top posts outperform, then turn it into reusable patterns.

1. Score every post against its own creator's normal (median) performance, so a small
   creator's breakout counts as much as a big creator's average post.
2. Count simple hook/format features in breakout posts vs everything else (no AI needed).
3. Ask Claude to name the hook patterns, story structures and topic angles behind the
   breakouts, as abstract templates (never their wording).
"""
from __future__ import annotations

import math
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from . import llm
from .llm import S, I, arr, obj
from .store import Post


def metric(p: Post) -> float:
    """Main reach number: views when the platform gives them, else likes + comments."""
    return float(p.views or (p.likes + 3 * p.comments))


def score(posts: list[Post]) -> list[dict]:
    by_creator: dict[tuple, list[Post]] = defaultdict(list)
    for p in posts:
        by_creator[(p.platform, p.creator)].append(p)
    rows = []
    for (_, _), ps in by_creator.items():
        base = statistics.median(metric(p) for p in ps) if len(ps) >= 3 else 0
        for p in ps:
            m = metric(p)
            if base > 0:
                outlier = m / base
            elif p.followers:
                outlier = m / max(p.followers * 0.1, 1)  # ~10% of followers is a typical post
            else:
                outlier = 1.0
            eng_den = p.views or p.followers or 0
            eng = (p.likes + p.comments + p.shares) / eng_den if eng_den else 0.0
            rows.append({"post": p, "metric": m, "outlier": round(outlier, 2),
                         "engagement": round(eng, 4),
                         "viral_score": round(outlier * math.log10(m + 10), 2)})
    rows.sort(key=lambda r: r["viral_score"], reverse=True)
    return rows


FEATURES = {
    "question hook": lambda t: t.strip().endswith("?") or bool(re.match(r"(?i)(why|what|how|is|are|do|does|can|should)\b", t)),
    "number in hook": lambda t: bool(re.search(r"\b\d+\b", t)),
    "speaks to 'you'": lambda t: bool(re.search(r"(?i)\byou(r|'re)?\b", t)),
    "warning / mistake": lambda t: bool(re.search(r"(?i)\b(stop|never|don'?t|mistake|wrong|worst|avoid|myth)\b", t)),
    "POV / storytime": lambda t: bool(re.search(r"(?i)\b(pov|storytime|when a client|my client)\b", t)),
    "how-to / try this": lambda t: bool(re.search(r"(?i)\b(how to|try this|do this|here'?s how)\b", t)),
    "insider / therapist secret": lambda t: bool(re.search(r"(?i)\b(secret|therapists?|nobody tells|what we|pro tip)\b", t)),
    "instant relief promise": lambda t: bool(re.search(r"(?i)\b(instant|seconds|in \d+ (sec|min)|immediately|relief)\b", t)),
    "short hook (<=8 words)": lambda t: 0 < len(t.split()) <= 8,
}


def hook_text(p: Post) -> str:
    return p.hook or p.title or p.caption.split("\n", 1)[0]


def feature_lift(rows: list[dict], top_frac: float = 0.15) -> list[dict]:
    if len(rows) < 8:
        return []
    k = max(3, int(len(rows) * top_frac))
    top, rest = rows[:k], rows[k:]
    out = []
    for name, fn in FEATURES.items():
        a = sum(fn(hook_text(r["post"])) for r in top) / len(top)
        b = sum(fn(hook_text(r["post"])) for r in rest) / max(len(rest), 1)
        out.append({"feature": name, "in_top_posts": round(a, 2), "in_other_posts": round(b, 2),
                    "lift": round((a + 0.01) / (b + 0.01), 2)})
    out.sort(key=lambda d: d["lift"], reverse=True)
    return out


def duration_buckets(rows: list[dict], k: int) -> dict:
    def bucket(d):
        if not d:
            return "unknown"
        return next(lbl for lim, lbl in [(20, "0-20s"), (40, "21-40s"), (65, "41-65s"),
                                          (180, "66s-3m"), (1e9, "3m+")] if d <= lim)
    return {"top_posts": dict(Counter(bucket(r["post"].duration_s) for r in rows[:k])),
            "all_posts": dict(Counter(bucket(r["post"].duration_s) for r in rows))}


PATTERN_SCHEMA = obj({
    "summary": S,
    "hook_patterns": arr(obj({
        "name": S, "template": S, "why_it_works": S, "seen_in_count": I,
        "platforms": arr(S), "example_in_our_own_words": S})),
    "structures": arr(obj({
        "name": S, "beats": arr(S), "typical_length_s": I, "best_platforms": arr(S)})),
    "topics": arr(obj({
        "topic": S, "evidence": S, "fresh_angles": arr(S)})),
    "platform_notes": arr(obj({"platform": S, "notes": arr(S)})),
    "cta_patterns": arr(S),
    "avoid": arr(S),
})

SYSTEM = """You are a short-form video strategist analysing the {label} niche.
You study why top posts outperform and describe the reusable mechanics: hook formulas,
story structures, pacing, topic angles, calls to action. You describe patterns
abstractly as templates with [slots]; you never reproduce a creator's sentences,
catchphrases, or distinctive bits, because the goal is original content.
Flag patterns that rely on exaggerated or unsupported health claims under "avoid"
rather than recommending them."""


def build_prompt(rows: list[dict], lift: list[dict], durations: dict, top_n: int) -> str:
    lines = []
    for r in rows[:top_n]:
        p = r["post"]
        bits = [f"[{p.platform}] @{p.creator} ({p.followers:,} followers) | "
                f"{int(r['metric']):,} {'views' if p.views else 'likes+comments'} | "
                f"{r['outlier']}x creator's normal | {int(p.duration_s) or '?'}s"]
        if p.hook:
            bits.append(f"  hook: {p.hook[:200]}")
        if p.title and p.title != p.hook:
            bits.append(f"  title: {p.title[:200]}")
        if p.caption and p.caption[:200] != p.title[:200]:
            bits.append(f"  caption: {p.caption[:300].replace(chr(10), ' ')}")
        if p.transcript:
            bits.append(f"  transcript excerpt: {p.transcript[:600].replace(chr(10), ' ')}")
        lines.append("\n".join(bits))
    plats = Counter(r["post"].platform for r in rows)
    return f"""Dataset: {len(rows)} posts from {len({(r['post'].platform, r['post'].creator) for r in rows})} creators ({dict(plats)}).
Posts are ranked by how far they beat their own creator's median.

Hook feature lift (share of top posts with the feature vs the rest):
{chr(10).join(f"- {d['feature']}: {d['in_top_posts']:.0%} vs {d['in_other_posts']:.0%} (lift {d['lift']})" for d in lift) or "- not enough data"}

Length of top posts vs all posts: {durations}

Top {min(top_n, len(rows))} breakout posts:

{chr(10).join(lines)}

Name the 6-10 hook patterns, 3-6 structures, and 8-12 topics that explain these breakouts.
For each hook pattern, write one example in brand-new words for this niche (not taken
from any post above). Count how many of the listed posts use each hook pattern."""


def run(posts: list[Post], niche: dict, out_dir: Path, top_n: int = 60,
        dry_run: bool = False) -> dict:
    rows = score(posts)
    lift = feature_lift(rows)
    k = max(3, int(len(rows) * 0.15))
    durations = duration_buckets(rows, k)
    stats = {
        "posts": len(rows),
        "creators": len({(r["post"].platform, r["post"].creator) for r in rows}),
        "by_platform": dict(Counter(r["post"].platform for r in rows)),
        "hook_feature_lift": lift,
        "durations": durations,
        "top_posts": [{"platform": r["post"].platform, "creator": r["post"].creator,
                       "url": r["post"].url, "hook_or_title": hook_text(r["post"])[:160],
                       "metric": int(r["metric"]), "outlier": r["outlier"],
                       "engagement": r["engagement"]} for r in rows[:top_n]],
    }
    prompt = build_prompt(rows, lift, durations, top_n)
    patterns = llm.structured(
        SYSTEM.format(label=niche["label"]), prompt, PATTERN_SCHEMA,
        dry_run_path=(out_dir / "prompts" / "analyze_prompt.md") if dry_run else None)
    return {"stats": stats, "patterns": patterns}


def report_md(result: dict) -> str:
    st, pat = result["stats"], result.get("patterns")
    out = [f"# Niche analysis\n\n{st['posts']} posts from {st['creators']} creators: {st['by_platform']}\n"]
    if pat:
        out.append(f"## Summary\n\n{pat['summary']}\n\n## Hook patterns\n")
        for h in pat["hook_patterns"]:
            out.append(f"- **{h['name']}** ({h['seen_in_count']} posts, {', '.join(h['platforms'])}): "
                       f"`{h['template']}`. {h['why_it_works']} Example: \"{h['example_in_our_own_words']}\"")
        out.append("\n## Structures\n")
        for s in pat["structures"]:
            out.append(f"- **{s['name']}** (~{s['typical_length_s']}s): " + " -> ".join(s["beats"]))
        out.append("\n## Topics\n")
        for t in pat["topics"]:
            out.append(f"- **{t['topic']}**: {t['evidence']} Angles: {'; '.join(t['fresh_angles'])}")
        out.append("\n## Avoid\n\n" + "\n".join(f"- {a}" for a in pat["avoid"]))
    out.append("\n## Hook features in breakout posts vs the rest\n\n| feature | top posts | others | lift |\n|---|---|---|---|")
    out += [f"| {d['feature']} | {d['in_top_posts']:.0%} | {d['in_other_posts']:.0%} | {d['lift']} |"
            for d in st["hook_feature_lift"]]
    out.append(f"\nLengths: {st['durations']}\n\n## Top breakout posts\n\n| platform | creator | hook/title | reach | x normal |\n|---|---|---|---|---|")
    out += [f"| {t['platform']} | {t['creator']} | {t['hook_or_title'].replace('|', '/')} | {t['metric']:,} | {t['outlier']} |"
            for t in st["top_posts"][:25]]
    return "\n".join(out) + "\n"
