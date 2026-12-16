"""Local checks run on every script before you see it.

* Health-claim lint: phrases that overpromise or step outside a massage therapist's
  scope (cure, detox, realign your spine...). Flagged for you to review, not silently cut.
* Originality: word-sequence overlap against every collected title/hook/caption/transcript,
  so nothing goes out that echoes a specific creator's wording.
* Pacing: spoken words vs target length (about 2.6 words per second for voiceover).
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .store import Post

RISKY = [
    (r"\bcur(e|es|ed|ing)\b", "Cure language. Massage does not cure conditions."),
    (r"\bheal(s|ed|ing)?\b", "'Heal' implies treatment. Prefer 'ease', 'relax', 'feel better'."),
    (r"\b(detox|toxins?|flush(es|ing)? out)\b", "Toxin-flushing claims are not supported by evidence."),
    (r"\b(guarantee[ds]?|100%|always works|never fails)\b", "Absolute promises."),
    (r"\b(permanent(ly)?|forever|for good)\b", "Permanent-fix promises."),
    (r"\b(realign|re-align|put .{0,15} back in place|pop .{0,10} back)\b", "Structural fix wording. Describe alignment as how the body reorganises or what clients notice."),
    (r"\b(diagnos\w*|you (have|probably have) (a |an )?\w+ (disorder|syndrome|disease|injury))", "Diagnosing viewers."),
    (r"\b(pinched nerve|herniat\w+|sciatica|disc bulge|slipped disc)\b", "Named medical condition: add 'see a doctor or PT' and avoid implying you treat it."),
    (r"\b(boost(s|ing)? (your )?immun\w*|weight loss|lose weight|burn fat|cellulite)\b", "Unsupported benefit claim."),
    (r"\b(breaks? up (scar tissue|knots|adhesions)|break down fascia)\b", "Mechanism claim not supported by current evidence."),
    (r"\b(doctors (don'?t|won'?t) (want|tell)|big pharma|they don'?t want you to know)\b", "Conspiracy framing."),
    (r"\b(instead of (seeing )?(a )?(doctor|physician|medication|surgery))\b", "Discourages medical care."),
    (r"\b(pregnan\w+|blood clot|dvt|cancer|chemo)\b", "Sensitive medical topic: needs a clear 'check with your doctor' line."),
]


def health_flags(text: str) -> list[dict]:
    out = []
    for pat, why in RISKY:
        for m in re.finditer(pat, text, flags=re.I):
            out.append({"match": m.group(0), "why": why})
    return out


def _words(t: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", t.lower())


def _ngrams(ws: list[str], n: int) -> set[tuple]:
    return {tuple(ws[i:i + n]) for i in range(len(ws) - n + 1)}


class OriginalityIndex:
    def __init__(self, posts: list[Post], n: int = 6):
        self.n = n
        self.grams: dict[tuple, str] = {}
        self.lines: list[tuple[str, str]] = []
        for p in posts:
            for field in (p.hook, p.title, p.caption, p.transcript):
                if not field:
                    continue
                for g in _ngrams(_words(field), n):
                    self.grams.setdefault(g, f"{p.platform} @{p.creator}")
            for line in (p.hook, p.title):
                if line and len(line.split()) >= 4:
                    self.lines.append((line.lower(), f"{p.platform} @{p.creator}"))

    def check(self, script_text: str, hook: str) -> list[dict]:
        flags = []
        hits = {}
        for g in _ngrams(_words(script_text), self.n):
            if g in self.grams:
                hits[" ".join(g)] = self.grams[g]
        for phrase, src in list(hits.items())[:5]:
            flags.append({"type": "shared phrase", "text": phrase, "source": src})
        h = hook.lower()
        for line, src in self.lines:
            r = SequenceMatcher(None, h, line).ratio()
            if r >= 0.75:
                flags.append({"type": "hook too close", "text": line, "source": src,
                              "similarity": round(r, 2)})
        return flags


WPS = 2.6


def pacing(script_text: str, target_s: int) -> dict:
    words = len(_words(script_text))
    est = round(words / WPS)
    return {"words": words, "estimated_seconds": est, "target_seconds": target_s,
            "ok": abs(est - target_s) <= max(5, target_s * 0.2)}
