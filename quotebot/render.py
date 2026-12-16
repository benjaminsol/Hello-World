"""Turn a clip + quote (+ optional music) into a finished MP4 with ffmpeg."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

@dataclass(frozen=True)
class Platform:
    label: str
    size: tuple[int, int]
    duration: float                      # default length in seconds
    safe: tuple[int, int, int, int]      # top, right, bottom, left margins in px kept clear of app UI
    hashtags: str = ""


# Safe zones are approximate (Dec 2026 creator guides) and lean conservative:
# vertical apps cover the bottom with captions/buttons and the right edge with
# like/comment/share icons, so the quote sits a little above center and left of the icons.
PLATFORMS = {
    "youtube":         Platform("YouTube", (1920, 1080), 20.0, (90, 140, 90, 140)),
    "youtube-shorts":  Platform("YouTube Shorts", (1080, 1920), 12.0, (180, 140, 420, 70), "#shorts"),
    "tiktok":          Platform("TikTok", (1080, 1920), 12.0, (180, 150, 480, 70), "#fyp"),
    "instagram-reels": Platform("Instagram Reels", (1080, 1920), 12.0, (230, 140, 440, 70), "#reels"),
    "instagram-feed":  Platform("Instagram feed", (1080, 1350), 12.0, (80, 80, 80, 80)),
    "facebook-reels":  Platform("Facebook Reels", (1080, 1920), 12.0, (230, 150, 480, 70), "#reels"),
}
ALIASES = {"shorts": "youtube-shorts", "landscape": "youtube", "reels": "instagram-reels"}


def safe_box(p: Platform) -> tuple[int, int, int, int]:
    """(left, top, right, bottom) of the area text may use."""
    W, H = p.size
    t, r, b, l = p.safe
    return l, t, W - r, H - b


# Tried in order; the first that exists is used. Override with --font.
SERIF_FONTS = [
    "/System/Library/Fonts/Supplemental/Georgia.ttf",
    "/Library/Fonts/Georgia.ttf",
    "C:/Windows/Fonts/georgia.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
]
SANS_FONTS = [
    "/System/Library/Fonts/Supplemental/Avenir Next.ttc",
    "/System/Library/Fonts/Helvetica.ttc",
    "C:/Windows/Fonts/segoeui.ttf",
    "/usr/share/fonts/opentype/inter/Inter-Medium.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def first_font(candidates: list[str]) -> str:
    for c in candidates:
        if Path(c).exists():
            return c
    raise FileNotFoundError("No usable font found; pass --font /path/to/font.ttf")


@dataclass
class Style:
    quote_font: str | None = None
    author_font: str | None = None
    text_color: tuple = (255, 255, 255)
    max_text_width: float = 0.82   # share of frame width the quote may use
    max_text_height: float = 0.45  # share of frame height the quote may use
    max_font_px: int = 96
    min_font_px: int = 40
    dim: float = 0.35              # how much to darken the footage behind the text (0-1)


def _wrap(draw, text: str, font, max_w: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _balance(draw, text, font, max_w) -> list[str]:
    """Wrap, then shrink the width so lines come out even (no lonely last word)."""
    lines = _wrap(draw, text, font, max_w)
    n = len(lines)
    if n < 2:
        return lines
    lo, hi = max_w * 0.5, max_w
    best = lines
    for _ in range(12):
        mid = (lo + hi) / 2
        trial = _wrap(draw, text, font, int(mid))
        if len(trial) <= n:
            best, hi = trial, mid
        else:
            lo = mid
    return best


def make_text_layer(size, quote: str, author: str, style: Style, out: Path, box=None) -> None:
    W, H = size
    bl, bt, br, bb = box or (0, 0, W, H)
    bw, bh = br - bl, bb - bt
    cx = bl + bw / 2
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    qfont_path = style.quote_font or first_font(SERIF_FONTS)
    afont_path = style.author_font or first_font(SANS_FONTS)
    max_w = int(min(W * style.max_text_width, bw * 0.96))
    max_h = int(min(H * style.max_text_height, bh * 0.9))

    # Largest font size whose wrapped quote fits the box.
    px = style.max_font_px
    while True:
        font = ImageFont.truetype(qfont_path, px)
        lines = _balance(draw, quote, font, max_w)
        line_h = int(px * 1.3)
        if (line_h * len(lines) <= max_h and all(draw.textlength(l, font=font) <= max_w for l in lines)) \
                or px <= style.min_font_px:
            break
        px -= 2

    afont = ImageFont.truetype(afont_path, max(28, int(px * 0.48)))
    author_line = f"\u2014 {author.upper()}" if author else ""
    gap = int(px * 0.9)
    block_h = line_h * len(lines) + (gap + afont.size if author_line else 0)
    y0 = int(bt + (bh - block_h) / 2)

    # Draw text into its own layer so we can add a soft shadow under it.
    text = Image.new("RGBA", size, (0, 0, 0, 0))
    td = ImageDraw.Draw(text)
    y = y0
    for line in lines:
        w = td.textlength(line, font=font)
        td.text((cx - w / 2, y), line, font=font, fill=style.text_color + (255,))
        y += line_h
    if author_line:
        y += gap
        # letter-spaced author name
        spacing = afont.size * 0.12
        widths = [td.textlength(ch, font=afont) for ch in author_line]
        total = sum(widths) + spacing * (len(author_line) - 1)
        x = cx - total / 2
        for ch, cw in zip(author_line, widths):
            td.text((x, y), ch, font=afont, fill=style.text_color + (225,))
            x += cw + spacing

    alpha = text.split()[3]
    shadow = Image.new("RGBA", size, (0, 0, 0, 0))
    shadow.putalpha(alpha.point(lambda a: int(a * 0.75)).filter(ImageFilter.GaussianBlur(px * 0.12)))
    img = Image.alpha_composite(img, shadow)
    img = Image.alpha_composite(img, text)
    img.save(out)


def make_dim_layer(size, style: Style, out: Path, box=None) -> None:
    """A soft dark band behind the text plus a light vignette, so text stays readable."""
    W, H = size
    bl, bt, br, bb = box or (0, 0, W, H)
    cy = (bt + bb) / 2 / H  # vertical center of the text area, 0-1
    small = (W // 8, H // 8)
    mask = Image.new("L", small, 0)
    d = ImageDraw.Draw(mask)
    a = int(255 * style.dim)
    d.rectangle([0, 0, small[0], small[1]], fill=int(a * 0.45))
    d.ellipse([-small[0] * 0.3, small[1] * (cy - 0.28), small[0] * 1.3, small[1] * (cy + 0.28)], fill=a)
    mask = mask.filter(ImageFilter.GaussianBlur(small[0] * 0.12)).resize(size, Image.BICUBIC)
    layer = Image.new("RGBA", size, (0, 0, 0, 255))
    layer.putalpha(mask)
    layer.save(out)


def probe_duration(path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(json.loads(r.stdout)["format"]["duration"])


def render(clip_path: Path, quote: str, author: str, out: Path, platform: str = "youtube-shorts",
           duration: float | None = None, music: Path | None = None, music_volume: float = 0.6,
           style: Style | None = None, work_dir: Path | None = None, fps: int = 30) -> Path:
    style = style or Style()
    plat = PLATFORMS[ALIASES.get(platform, platform)]
    W, H = plat.size
    box = safe_box(plat)
    duration = duration or plat.duration
    work_dir = work_dir or out.parent
    work_dir.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    text_png = work_dir / f"{out.stem}_text.png"
    dim_png = work_dir / f"{out.stem}_dim.png"
    make_text_layer((W, H), quote, author, style, text_png, box)
    make_dim_layer((W, H), style, dim_png, box)

    D = duration
    clip_len = probe_duration(clip_path)
    loop = ["-stream_loop", "-1"] if clip_len < D else []
    # Start a little into long clips; openings are often shaky.
    ss = ["-ss", f"{min(2.0, max(0.0, clip_len - D) / 2):.2f}"] if clip_len > D + 1 else []

    t_in, t_in_d = 0.8, 1.2          # quote fades in
    t_out_d = 1.0                    # quote fades out
    t_out = max(t_in + t_in_d + 1, D - 1.6)

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           *loop, *ss, "-i", str(clip_path),
           "-loop", "1", "-i", str(dim_png),
           "-loop", "1", "-i", str(text_png)]
    if music:
        cmd += ["-stream_loop", "-1", "-i", str(music)]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]

    # Slow push-in (Ken Burns, about 6% over the clip) for a bit of life.
    vf = (
        f"[0:v]fps={fps},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
        f"setsar=1,trim=duration={D},setpts=PTS-STARTPTS,"
        f"scale=w='trunc({W}*(1+0.06*t/{D})/2)*2':h='trunc({H}*(1+0.06*t/{D})/2)*2':eval=frame,"
        f"crop={W}:{H}[bg];"
        f"[1:v]format=rgba,trim=duration={D}[dim];"
        f"[2:v]format=rgba,trim=duration={D},"
        f"fade=t=in:st={t_in}:d={t_in_d}:alpha=1,fade=t=out:st={t_out}:d={t_out_d}:alpha=1[txt];"
        f"[bg][dim]overlay=0:0:shortest=1[b1];[b1][txt]overlay=0:0:shortest=1,"
        f"fade=t=in:st=0:d=0.6,fade=t=out:st={D-0.8:.2f}:d=0.8,format=yuv420p[v]"
    )
    af = (f"[3:a]atrim=duration={D},asetpts=PTS-STARTPTS,volume={music_volume},"
          f"afade=t=in:st=0:d=1.5,afade=t=out:st={D-2:.2f}:d=2,"
          f"aformat=sample_rates=48000:channel_layouts=stereo[a]")
    cmd += ["-filter_complex", vf + ";" + af, "-map", "[v]", "-map", "[a]",
            "-t", f"{D}", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
            "-profile:v", "high", "-r", str(fps), "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    text_png.unlink(missing_ok=True)
    dim_png.unlink(missing_ok=True)
    return out
