"""Write original voiceover scripts from the niche patterns."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from . import guardrails, llm
from .llm import S, I, arr, obj

PLATFORM_LENGTH = {"tiktok": 35, "instagram": 30, "facebook": 40, "youtube-shorts": 40, "youtube": 240}

SCRIPT_SCHEMA = obj({"scripts": arr(obj({
    "title": S,
    "platform": S,
    "topic": S,
    "hook_pattern_used": S,
    "structure_used": S,
    "target_length_s": I,
    "hook": S,
    "on_screen_hook_text": S,
    "beats": arr(obj({"time": S, "voiceover": S, "on_screen_text": S, "b_roll": S, "stock_search": S})),
    "cta": S,
    "caption": S,
    "hashtags": arr(S),
    "health_claims": arr(obj({
        "claim": S, "basis": S,
        "confidence": {"type": "string", "enum": ["well established", "some evidence", "opinion/experience"]}})),
    "safety_line": S,
    "why_this_should_perform": S,
}))})

SYSTEM = """You write short-form voiceover scripts for {persona} in the {label} niche.
The creator records the voiceover themselves, so write for the ear: short sentences,
contractions, one idea per line, natural pauses, no jargon without a plain-words follow up.

Originality rules (platforms demote unoriginal content):
- Use the supplied patterns as mechanics only. Every line must be new wording.
- Never reuse a creator's phrases, catchphrases, names, or signature bits.
- Bring a specific, concrete detail or personal-angle slot (e.g. "[your client story]")
  so the creator can make it their own.

Health accuracy rules:
- {scope}
- Only state things that are well established or clearly framed as experience/opinion.
  List every factual health claim in health_claims with its basis and honest confidence.
- No cure, detox, permanent-fix, alignment, weight-loss or immunity claims. No diagnosing.
- If the topic touches pain that could be serious, include a one-line safety_line telling
  people when to see a doctor or physical therapist. Otherwise safety_line can be "".
- Prefer "can help you feel", "many people find", "research suggests" over promises.{brand_block}"""

BRAND_BLOCK = """

Every script promotes the creator's own technique, {name}:
{approach}

Key ideas to draw on (one or two per script, in plain words):
{key_ideas}

Content pillars to rotate through:
{pillars}

Tie whatever trending topic or hook you use back to this approach, so a viewer finishes
knowing what makes {name} different. Mention it by name at least once, naturally.
CTA ideas: {ctas}. Always include #{tag} in hashtags.
How to talk about results: {wording}{material}"""

MATERIAL_BLOCK = """

The creator's own writing is below. It is theirs, so you may reuse its phrasing and
build on its ideas freely (the originality rules apply only to other creators).
{texts}"""

MATERIAL_DIR = Path(__file__).parent / "brand_material"


def load_material(brand_key: str | None, source: Path | None = None) -> list[tuple[str, str]]:
    if source:
        return [(source.name, source.read_text())]
    folder = MATERIAL_DIR / (brand_key or "")
    if not brand_key or not folder.is_dir():
        return []
    return [(f.name, f.read_text()) for f in sorted(folder.iterdir()) if f.suffix in (".md", ".txt")]


def brand_block(brand: dict | None, material: list[tuple[str, str]] = ()) -> str:
    if not brand:
        return ""
    mat = (MATERIAL_BLOCK.format(texts="\n\n".join(f"<material file=\"{n}\">\n{t.strip()}\n</material>"
                                                    for n, t in material)) if material else "")
    return BRAND_BLOCK.format(
        name=brand["name"], approach=brand["approach"],
        key_ideas="\n".join(f"- {k}" for k in brand["key_ideas"]),
        pillars="\n".join(f"- {k}" for k in brand["pillars"]),
        ctas="; ".join(brand["cta_ideas"]), tag=brand["hashtags"][0],
        wording=brand["wording_rules"], material=mat)


def _recent_titles(out_dir: Path, n: int = 40) -> list[str]:
    log = out_dir / "scripts_log.json"
    return json.loads(log.read_text())[-n:] if log.exists() else []


def build_prompt(patterns: dict | None, stats: dict | None, platform: str, count: int,
                 length_s: int, topic: str | None, niche: dict, avoid_titles: list[str],
                 brand: dict | None = None) -> str:
    parts = []
    if patterns:
        parts.append("Niche patterns from the analysis of top creators' breakout posts:\n"
                     + json.dumps({k: patterns[k] for k in ("hook_patterns", "structures", "topics", "platform_notes", "cta_patterns", "avoid") if k in patterns}, indent=1))
    else:
        parts.append("No analysis yet. Use proven short-form mechanics (curiosity hook, "
                     "myth-bust, quick demo, list) and these topic seeds: " + "; ".join(niche["topics"]))
    if brand:
        parts.append(f"Use the trend patterns for packaging (hook, structure, pacing). The substance "
                     f"comes from {brand['name']}, as described in your instructions.")
    if stats and stats.get("hook_feature_lift"):
        top = [d["feature"] for d in stats["hook_feature_lift"][:4]]
        parts.append(f"Hook features most over-represented in breakouts: {', '.join(top)}.")
    parts.append(f"""Write {count} scripts for {platform}, each about {length_s} seconds of voiceover
(~{int(length_s * guardrails.WPS)} spoken words, hook included).
{"Topic for all scripts: " + topic if topic else "Pick different topics and different hook patterns for each script, favouring the strongest patterns."}
The hook must land in the first 2 seconds. Use beats with rough timestamps ("0-3s").
b_roll: what to film for each beat. stock_search: a 2-4 word stock-footage search for the
same shot (e.g. "woman desk neck stretch"), used when no own clip exists.
Hashtags: 3-6, niche relevant, no banned or misleading tags.""")
    if avoid_titles:
        parts.append("Already written, don't repeat these ideas: " + "; ".join(avoid_titles))
    return "\n\n".join(parts)


def spoken_text(s: dict) -> str:
    return " ".join([s["hook"]] + [b["voiceover"] for b in s["beats"]] + [s["cta"], s.get("safety_line", "")])


def slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:50]


def to_markdown(s: dict, checks: dict) -> str:
    out = [f"# {s['title']}", "",
           f"**Platform:** {s['platform']} · **Length:** ~{s['target_length_s']}s "
           f"({checks['pacing']['words']} words, reads in ~{checks['pacing']['estimated_seconds']}s) · "
           f"**Topic:** {s['topic']}",
           f"**Hook pattern:** {s['hook_pattern_used']} · **Structure:** {s['structure_used']}", ""]
    flags = checks["health"] + checks["originality"]
    if flags:
        out.append("> **Review before recording:**")
        out += [f"> - Health wording \"{f['match']}\": {f['why']}" for f in checks["health"]]
        out += [f"> - Originality ({f['type']}): \"{f['text']}\" also appears in {f['source']}. Reword it."
                for f in checks["originality"]]
        out.append("")
    if not checks["pacing"]["ok"]:
        out += [f"> Pacing: reads in ~{checks['pacing']['estimated_seconds']}s vs {s['target_length_s']}s target.", ""]
    out += ["## Voiceover (read this)", "", f"**HOOK:** {s['hook']}", ""]
    out += [f"{b['voiceover']}" for b in s["beats"]]
    out += ["", f"{s['cta']}"]
    if s.get("safety_line"):
        out += ["", f"_{s['safety_line']}_"]
    out += ["", "## Shot list", "", "| time | voiceover | on-screen text | b-roll |", "|---|---|---|---|",
            f"| 0-2s | {s['hook']} | {s['on_screen_hook_text']} | |"]
    out += [f"| {b['time']} | {b['voiceover']} | {b['on_screen_text']} | {b['b_roll']} |" for b in s["beats"]]
    out += ["", "## Caption", "", s["caption"], "", " ".join("#" + h.lstrip("#") for h in s["hashtags"]),
            "", "## Health claims in this script", ""]
    out += [f"- {c['claim']} ({c['confidence']}): {c['basis']}" for c in s["health_claims"]] or ["- none"]
    out += ["", f"_Why it should perform: {s['why_this_should_perform']}_", ""]
    return "\n".join(out)


def run(*, patterns: dict | None, stats: dict | None, posts, niche: dict, out_dir: Path,
        platform: str, count: int, length_s: int | None, topic: str | None, persona: str | None,
        brand: dict | None = None, brand_key: str | None = None, source: Path | None = None,
        dry_run: bool = False) -> list[Path]:
    length_s = length_s or PLATFORM_LENGTH.get(platform, 35)
    prompt = build_prompt(patterns, stats, platform, count, length_s, topic, niche,
                          _recent_titles(out_dir), brand)
    persona = persona or (brand or {}).get("persona") or "a massage therapist and wellness creator"
    system = SYSTEM.format(persona=persona, label=niche["label"], scope=niche["scope_notes"],
                           brand_block=brand_block(brand, load_material(brand_key, source)))
    if source:
        prompt += (f"\n\nBuild every script on the creator's piece \"{source.name}\": different "
                   "hooks, angles and lengths of the same idea, keeping its strongest lines.")
    result = llm.structured(system, prompt, SCRIPT_SCHEMA,
                            dry_run_path=(out_dir / "prompts" / "write_prompt.md") if dry_run else None)
    if result is None:
        return [out_dir / "prompts" / "write_prompt.md"]
    return save(result["scripts"], posts, out_dir)


def save(scripts: list[dict], posts, out_dir: Path) -> list[Path]:
    index = guardrails.OriginalityIndex(posts)
    sdir = out_dir / "scripts"
    sdir.mkdir(parents=True, exist_ok=True)
    paths = []
    for s in scripts:
        text = spoken_text(s)
        # the safety line names conditions on purpose, so it isn't linted
        claims_text = text.replace(s.get("safety_line", ""), "") if s.get("safety_line") else text
        checks = {"health": guardrails.health_flags(claims_text + " " + s["caption"]),
                  "originality": index.check(text, s["hook"]),
                  "pacing": guardrails.pacing(text, s["target_length_s"])}
        base = sdir / f"{date.today()}-{s['platform']}-{slug(s['title'])}"
        base.with_suffix(".md").write_text(to_markdown(s, checks))
        base.with_suffix(".json").write_text(json.dumps({"script": s, "checks": checks}, indent=2))
        paths.append(base.with_suffix(".md"))
    log = out_dir / "scripts_log.json"
    titles = (json.loads(log.read_text()) if log.exists() else []) + [s["title"] for s in scripts]
    log.write_text(json.dumps(titles, indent=1))
    return paths
