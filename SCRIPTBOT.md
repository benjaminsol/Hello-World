# Viral-trend voiceover script bot

Scripts promote **Transformational Massage** by default: the trend analysis decides the
packaging (hooks, structure, pacing) and the technique supplies the substance (awareness,
elongation, space, deep muscle locks, alignment shifts, proprioception and function).

Studies the top creators in a niche (starting with massage / bodywork), finds what their
breakout posts have in common (hooks, structure, length, topics), and writes **original**
voiceover scripts for you to record. Every script comes with a shot list, caption,
hashtags, a list of its health claims, and automatic checks for risky health wording and
for phrases that echo another creator.

```
collect  ->  data/posts.jsonl  ->  analyze  ->  data/patterns.json + analysis.md  ->  write  ->  data/scripts/*.md
```

## Setup

```bash
pip install -r requirements.txt
ant auth login            # or: export ANTHROPIC_API_KEY=...
```

## 1. Collect posts (official sources only)

Scraping TikTok, Instagram, YouTube or Facebook breaks their terms, so each platform uses
what it officially allows:

| platform | how | what you need |
|---|---|---|
| YouTube | `python -m scriptbot collect-youtube` finds ~100 top channels for the niche's search terms, then reads each one's last 50 uploads with views, likes, comments, length | Free `YOUTUBE_API_KEY` (Google Cloud console, enable YouTube Data API v3). A run uses ~2-3k of the 10k daily quota. |
| Instagram | `python -m scriptbot collect-instagram creators.txt` reads public posts and like/comment counts of the Business/Creator accounts you list (Meta's Business Discovery API) | Your own IG professional account linked to a Facebook Page, a Meta developer app, `IG_USER_ID` and `IG_ACCESS_TOKEN`. Template: `scriptbot/templates/instagram_usernames.txt` |
| TikTok | `python -m scriptbot import tiktok.csv` | TikTok's Research API is for non-commercial academic research only, so use a CSV: from TikTok Creative Center, your own browsing, or a licensed analytics tool export |
| Facebook | `python -m scriptbot import facebook.csv` | Meta doesn't offer other Pages' post stats without app review, so same CSV route |

CSV columns (template in `scriptbot/templates/posts_template.csv`): `platform, creator,
followers, url, title, caption, hook, transcript, views, likes, comments, shares,
duration_s, posted_at`. Numbers like `1.2M` and `85k` are fine. Only platform, creator and
url are required, but the hook (first line said) helps the analysis most.

## 2. Analyze

```bash
python -m scriptbot analyze               # all platforms
python -m scriptbot analyze --platform tiktok
```

Each post is scored against its own creator's median, so a small creator's breakout counts
as much as a big creator's average post. The bot counts hook features (questions, "you",
numbers, myth/mistake framing...) in breakouts vs everything else, then Claude names the
hook patterns, structures and topic angles as templates. Output: `data/analysis.md`.

## 3. Write scripts

```bash
python -m scriptbot write --platform tiktok --count 5
python -m scriptbot write --platform youtube-shorts --topic "tension headaches" --count 3
python -m scriptbot write --brand none           # general massage scripts, no technique
python -m scriptbot write --persona "the founder of Transformational Massage in Denver"
```

The technique profile (description, key ideas, content pillars, CTAs, how to talk about
alignment results) lives in `BRANDS` in `scriptbot/niches.py`. Edit it there as your
wording evolves.

Your own writing goes in `scriptbot/brand_material/transformational/` (one file per
piece). The writer reads all of it and may reuse your wording. To build scripts from one
piece only:

```bash
python -m scriptbot write --source scriptbot/brand_material/transformational/posture-two-points.md --count 4
```

Platforms: `tiktok` (35s), `instagram` (30s), `facebook` (40s), `youtube-shorts` (40s),
`youtube` (4 min). Override with `--length`. Scripts land in `data/scripts/` as Markdown
(read the **Voiceover** section straight off your phone) plus JSON. Titles already written
are remembered so new runs don't repeat ideas. See `scriptbot/examples/` for what a script
looks like.

Any script with a **Review before recording** box has wording to fix: health claims that
overpromise or step outside massage scope (cure, detox, realign, named conditions), or a
phrase that also appears in a collected post.

`--dry-run` on `analyze` or `write` saves the exact prompt to `data/prompts/` without
calling Claude.

## 4. Make the video

Needs ffmpeg (`brew install ffmpeg` on a Mac).

```bash
# 1. Record-along preview: silent video, the line to read shown in yellow, timed at a natural pace
python -m scriptbot video data/scripts/2026-12-16-tiktok-stop-what-you-re-doing.json --clips my_clips/

# 2. Record your voiceover (phone voice memo is fine), then build the final video
python -m scriptbot video data/scripts/2026-12-16-tiktok-stop-what-you-re-doing.json \
    --clips my_clips/ --voiceover stop.m4a --music music/calm.mp3
```

Each part of the script (hook, each beat, call to action) becomes one shot with its
on-screen text, kept clear of the app's buttons. With `--voiceover`, shot lengths follow
your recording (split by how many words each part has), so read at a steady pace.

Footage, in order of preference:
1. Your own clips in `--clips`. Name them `01_...mp4`, `02_...mp4` to set which shot uses
   which clip (1 = hook). Unnumbered clips are matched by words in the b-roll note.
2. Stock b-roll from Pexels / Pixabay (set `PEXELS_API_KEY` and/or `PIXABAY_API_KEY`),
   searched from each beat's `stock_search` / b-roll note. Credits are written to
   `<video>.credits.txt`.

3. Animated graphics made in code. `python -m scriptbot.motion.psoas OUT --script <json>`
   draws the psoas explainer (anatomy, finding it, leg-raise check, breathing, safety)
   as numbered clips for `--clips OUT`. `--clean` gives a silent version without the
   reading line.

Filming yourself demonstrating is the strongest option: platforms reward original footage
and it shows the technique. Stock fills the gaps.

## Health accuracy

Scripts follow massage scope of practice: no diagnosing, no cure/detox/alignment/weight
loss claims, a "see a doctor or PT" line whenever pain could be serious, and every factual
claim listed with its basis and confidence. The rules live in `scriptbot/niches.py`
(`scope_notes`) and `scriptbot/guardrails.py`. You're still the final check before posting.

## Adding a niche

Copy the `massage` block in `scriptbot/niches.py`, change the search terms, hashtags,
topics and scope notes, then pass `--niche yourniche`.

## Tests

`python tests/test_scriptbot.py` (offline, uses `scriptbot/samples/sample_posts.csv`,
which is made-up sample data).
