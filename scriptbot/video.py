"""Turn a script into a finished vertical (or horizontal) video with ffmpeg.

Each part of the script (hook, every beat, CTA) becomes one shot:
  * footage: your own clips first (--clips folder), else Pexels/Pixabay stock matched to
    the beat's b-roll note
  * on-screen text from the script, kept inside the platform's safe zone
  * audio: your recorded voiceover (--voiceover); shot lengths follow your recording,
    split by how many words each part has

Without a voiceover, --preview makes a silent "record-along" video: each shot shows the
line to read at the bottom, timed at a natural pace, so you can record while it plays.
"""
from __future__ import annotations

import json
import random
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import stock
from .guardrails import WPS

# size, safe margins (top, right, bottom, left) kept clear of app buttons and captions
FORMATS = {
    "tiktok":         ((1080, 1920), (180, 150, 480, 70)),
    "instagram":      ((1080, 1920), (230, 140, 440, 70)),
    "facebook":       ((1080, 1920), (230, 150, 480, 70)),
    "youtube-shorts": ((1080, 1920), (180, 140, 420, 70)),
    "youtube":        ((1920, 1080), (90, 140, 90, 140)),
}
FONTS = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
FALLBACK_QUERIES = ["massage therapy", "relaxing spa", "stretching", "calm nature"]
STOP = set("a an the of on to in at for with and or your you my me i it its is are be this that "
           "then than from by as into out up down over under quick cuts close shot view wide side "
           "slow motion timelapse labels simple screen showing someone person".split())


@dataclass
class Shot:
    voiceover: str
    on_screen: str
    b_roll: str
    query: str
    seconds: float = 0.0


def _font(size: int):
    for f in FONTS:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def query_from(b_roll: str) -> str:
    words = [w for w in re.findall(r"[a-z]+", b_roll.lower()) if w not in STOP and len(w) > 2]
    return " ".join(words[:3]) or FALLBACK_QUERIES[0]


def shots_from_script(s: dict) -> list[Shot]:
    beats = s["beats"]
    first_broll = beats[0]["b_roll"] if beats else s["topic"]
    shots = [Shot(s["hook"], s.get("on_screen_hook_text", ""), first_broll,
                  beats[0].get("stock_search") or query_from(first_broll) if beats else s["topic"])]
    for b in beats:
        shots.append(Shot(b["voiceover"], b.get("on_screen_text", ""), b.get("b_roll", ""),
                          b.get("stock_search") or query_from(b.get("b_roll", ""))))
    tail = " ".join(x for x in (s.get("cta", ""), s.get("safety_line", "")) if x)
    if tail:
        last = shots[-1]
        shots.append(Shot(tail, s.get("cta", ""), last.b_roll, last.query))
    return shots


def _words(t: str) -> int:
    return max(1, len(re.findall(r"[A-Za-z0-9']+", t)))


def time_shots(shots: list[Shot], total: float | None) -> float:
    words = [_words(sh.voiceover) for sh in shots]
    total = total or sum(words) / WPS + 0.6 * len(shots)   # natural pause between lines
    for sh, w in zip(shots, words):
        sh.seconds = max(1.5, total * w / sum(words))
    return sum(sh.seconds for sh in shots)


def probe_duration(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def _wrap(draw, text, font, max_w):
    lines, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if draw.textlength(t, font=font) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def _boxed_text(draw, text, font, cx, y, max_w, fg, bg, pad=28, gap=12):
    lines = _wrap(draw, text, font, max_w)
    lh = font.size + gap
    widest = max(draw.textlength(l, font=font) for l in lines)
    h = lh * len(lines) - gap
    draw.rounded_rectangle([cx - widest / 2 - pad, y - pad, cx + widest / 2 + pad, y + h + pad],
                           radius=24, fill=bg)
    for i, l in enumerate(lines):
        draw.text((cx - draw.textlength(l, font=font) / 2, y + i * lh), l, font=font, fill=fg)
    return y + h + pad


def text_layer(size, safe, shot: Shot, preview: bool, out: Path):
    W, H = size
    t, r, b, l = safe
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, max_w = (l + W - r) / 2, (W - r - l) * 0.9
    if shot.on_screen:
        size = int(W * 0.062)
        while size > W * 0.042 and len(_wrap(d, shot.on_screen, _font(size), max_w)) > 3:
            size -= 4   # long text: shrink rather than push into the picture
        _boxed_text(d, shot.on_screen, _font(size), cx, t + (H - t - b) * 0.04,
                    max_w, (255, 255, 255, 255), (0, 0, 0, 165))
    if preview:
        f = _font(int(W * 0.04))
        lines = _wrap(d, shot.voiceover, f, W * 0.86)
        y = H - 60 - (f.size + 12) * len(lines) - 56
        _boxed_text(d, shot.voiceover, f, W / 2, y, W * 0.86, (255, 230, 90, 255), (0, 0, 0, 200))
        d.text((40, 40), "PREVIEW · read the yellow line", font=_font(int(W * 0.028)), fill=(255, 255, 255, 200))
    img.save(out)


def render_shot(clip: Path, overlay: Path, size, seconds: float, out: Path, start: float = 0.0):
    W, H = size
    vf = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps=30,"
          f"format=yuv420p[bg];[bg][1:v]overlay=0:0,format=yuv420p")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-ss", f"{start:.2f}",
                    "-i", str(clip), "-i", str(overlay), "-filter_complex", vf, "-t", f"{seconds:.3f}",
                    "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", "30", str(out)],
                   check=True)


def pick_clips(shots, clips_dir: str | None, orientation: str, size, cache: Path, log) -> list[tuple[Path, str]]:
    """Own clips named 01_*, 02_* ... map to shots in order; otherwise match by keyword, then stock."""
    own = []
    if clips_dir and Path(clips_dir).is_dir():
        own = [p for p in sorted(Path(clips_dir).rglob("*")) if p.suffix.lower() in stock.VIDEO_EXTS]
    sources = stock.build_sources(None)
    local = stock.LocalSource(Path(clips_dir)) if own else None
    rng, used, picked = random.Random(7), set(), []
    for i, sh in enumerate(shots, 1):
        numbered = [p for p in own if re.match(rf"0*{i}([_\- .]|$)", p.stem)]
        if numbered:
            picked.append((numbered[0], f"your clip {numbered[0].name}"))
            continue
        if local:
            words = sh.query.split()
            match = [p for p in own if any(w in p.stem.lower() for w in words)]
            if match:
                picked.append((match[0], f"your clip {match[0].name}"))
                continue
        clip = None
        for q in [sh.query] + FALLBACK_QUERIES:
            if not sources:
                break
            try:
                clip = stock.find_clip(sources, q, orientation, size, sh.seconds, used, rng)
                break
            except RuntimeError:
                continue
        if clip:
            used.add(clip.key)
            picked.append((stock.download(clip, cache), clip.credit))
        elif own:
            p = own[(i - 1) % len(own)]
            picked.append((p, f"your clip {p.name}"))
        else:
            raise SystemExit("No footage: pass --clips <folder> with your own videos, or set "
                             "PEXELS_API_KEY / PIXABAY_API_KEY for stock b-roll.")
        log(f"  shot {i}: {picked[-1][1]} ({sh.query})")
    return picked


def make(script_path: Path, out: Path | None = None, voiceover: Path | None = None,
         clips: str | None = None, music: Path | None = None, music_volume: float = 0.12,
         preview: bool = False, platform: str | None = None, clean: bool = False, log=print) -> Path:
    data = json.loads(Path(script_path).read_text())
    s = data.get("script", data)
    plat = platform or s["platform"]
    size, safe = FORMATS.get(plat, FORMATS["tiktok"])
    orientation = "portrait" if size[1] > size[0] else "landscape"
    shots = shots_from_script(s)
    vo_len = probe_duration(voiceover) if voiceover else None
    total = time_shots(shots, vo_len)
    preview = preview or not (voiceover or clean)
    if out is None:
        base = Path(script_path).with_suffix("")
        out = base.parent / (base.name + ("-preview" if preview else "-silent" if not voiceover else "") + ".mp4")
    log(f"{s['title']}: {len(shots)} shots, {total:.0f}s, {size[0]}x{size[1]}")

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        picked = pick_clips(shots, clips, orientation, size, Path(script_path).parent.parent / "footage_cache", log)
        parts = []
        for i, (sh, (clip, _)) in enumerate(zip(shots, picked)):
            ov, seg = td / f"ov{i}.png", td / f"seg{i:02d}.mp4"
            text_layer(size, safe, sh, preview, ov)
            render_shot(clip, ov, size, sh.seconds, seg)
            parts.append(seg)
        lst = td / "list.txt"
        lst.write_text("".join(f"file '{p}'\n" for p in parts))
        silent = td / "video.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                        "-c", "copy", str(silent)], check=True)

        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent)]
        if voiceover:
            cmd += ["-i", str(voiceover)]
        else:
            cmd += ["-f", "lavfi", "-t", f"{total:.2f}", "-i", "anullsrc=r=48000:cl=stereo"]
        if music:
            cmd += ["-stream_loop", "-1", "-i", str(music)]
            filt = (f"[1:a]aresample=48000[v];[2:a]volume={music_volume},aresample=48000[m];"
                    f"[v][m]amix=inputs=2:duration=first:dropout_transition=0[a]")
            cmd += ["-filter_complex", filt, "-map", "0:v", "-map", "[a]"]
        else:
            cmd += ["-map", "0:v", "-map", "1:a"]
        cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.2f}",
                "-movflags", "+faststart", str(out)]
        subprocess.run(cmd, check=True)

    credits = sorted({c for _, c in picked if not c.startswith("your clip")})
    if credits:
        out.with_suffix(".credits.txt").write_text("\n".join(credits) + "\n")
    log(f"Wrote {out}")
    return out
