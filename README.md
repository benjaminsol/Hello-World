# Quote video bot

Makes short YouTube videos: an inspiring quote over royalty free landscape footage,
with fades, a slow push-in, optional background music, and a ready-to-paste
title and description.

## Setup

1. Install ffmpeg (`brew install ffmpeg` on a Mac) and Python 3.10+.
2. `pip install -r requirements.txt`
3. Get a free API key from one or both footage sources (both allow commercial use
   on YouTube with no attribution required):
   - Pexels: https://www.pexels.com/api/  ->  `export PEXELS_API_KEY=...`
   - Pixabay: https://pixabay.com/api/docs/  ->  `export PIXABAY_API_KEY=...`

   Or skip keys and point `--clips` at a folder of your own clips.

## Use

```bash
python -m quotebot make                          # 1 YouTube Short, random quote + random landscape
python -m quotebot make --platform all           # same quote, one video per platform
python -m quotebot make --platform youtube,tiktok,instagram-reels
python -m quotebot make --count 5 --music music/ # 5 Shorts, random track from music/
python -m quotebot make --query "misty forest" --duration 15
python -m quotebot make --quote "Stay curious." --author "Ben"
python -m quotebot quotes                        # list the quote library
```

Each video lands in `output/` with a `.txt` next to it holding the YouTube title,
description, hashtags and footage credit. `output/state.json` remembers which
quotes and clips were used so new videos don't repeat them.

## Platforms

Each platform gets its own size, default length and caption file. On vertical
apps the quote is kept inside a "safe zone" so the app's buttons and captions
don't cover it. When you render several platforms at once, vertical ones share a
portrait clip and YouTube gets a landscape clip of the same scene search.

| `--platform` | size | default length | notes |
|---|---|---|---|
| `youtube` | 1920x1080 | 20s | regular video, title + description |
| `youtube-shorts` (default) | 1080x1920 | 12s | adds #shorts |
| `tiktok` | 1080x1920 | 12s | extra bottom margin for captions |
| `instagram-reels` | 1080x1920 | 12s | |
| `instagram-feed` | 1080x1350 | 12s | 4:5 feed post |
| `facebook-reels` | 1080x1920 | 12s | |

Safe zone margins are approximate and live in `PLATFORMS` in `quotebot/render.py`.

## Music

Put royalty free tracks in a folder and pass `--music <folder>`. Good free sources:
YouTube Audio Library (in YouTube Studio), Pixabay Music. Without `--music` the
video has a silent audio track.

## Quotes

To use the larger 50 quote library from the quote sourcing work, pass
`--quotes ../quotes/quotes_starter.json` (before `make`).


`quotebot/quotes.json` holds a starter library of public domain quotes
(Lao Tzu, Marcus Aurelius, Seneca, Thoreau, Emerson, Muir and others). Add your own
in the same shape. Stick to public domain or your own words to stay clear of
copyright, and check attributions, since many popular quotes are misattributed.

## Options worth knowing

| flag | default | what it does |
|---|---|---|
| `--platform` | `youtube-shorts` | comma list, or `all` |
| `--duration` | per platform | seconds |
| `--dim` | 0.35 | how much to darken footage behind the text |
| `--font` | Georgia/DejaVu Serif | quote font file |
| `--music-volume` | 0.6 | music level |
