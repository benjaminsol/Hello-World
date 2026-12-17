"""Offline checks: python -m pytest tests/  (or python tests/test_scriptbot.py)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tempfile

from scriptbot import analyze, guardrails, importer, write
from scriptbot.store import Post

SAMPLES = Path(__file__).resolve().parents[1] / "scriptbot" / "samples"


def test_import_and_score():
    posts = importer.import_csv(SAMPLES / "sample_posts.csv")
    assert len(posts) == 64 and posts[0].views > 0
    rows = analyze.score(posts)
    assert rows[0]["outlier"] > 3          # breakouts rise to the top
    assert analyze.feature_lift(rows)


def test_number_parsing():
    assert importer._num("1.2M") == 1_200_000 and importer._num("85k") == 85_000 and importer._num("") == 0


def test_health_flags():
    bad = guardrails.health_flags("This will detox your body and cure sciatica permanently")
    assert {f["match"].lower() for f in bad} >= {"detox", "cure", "sciatica", "permanently"}
    assert not guardrails.health_flags("Many people find this helps them feel looser.")


def test_originality():
    idx = guardrails.OriginalityIndex([Post("tiktok", "x", "1", hook="Stop stretching your neck like this every morning")])
    assert idx.check("ok so stop stretching your neck like this every morning please", "Stop stretching your neck like this")
    assert not idx.check("Your shoulders are doing your neck's job.", "Your shoulders are doing your neck's job")


def test_save_markdown():
    s = {"title": "T", "platform": "tiktok", "topic": "x", "hook_pattern_used": "h", "structure_used": "s",
         "target_length_s": 10, "hook": "Hook line here.", "on_screen_hook_text": "HOOK",
         "beats": [{"time": "2-8s", "voiceover": "Body line one. Body line two.", "on_screen_text": "", "b_roll": "hands"}],
         "cta": "Follow for more.", "caption": "cap", "hashtags": ["massage"],
         "health_claims": [], "safety_line": "", "why_this_should_perform": "because"}
    with tempfile.TemporaryDirectory() as d:
        [p] = write.save([s], [], Path(d))
        assert "## Voiceover" in p.read_text()


def test_video_timing():
    import json
    from scriptbot import video
    s = json.loads((SAMPLES.parent / "examples" / "2026-12-16-tiktok-stop-what-you-re-doing.json").read_text())["script"]
    shots = video.shots_from_script(s)
    assert len(shots) == len(s["beats"]) + 2
    assert abs(video.time_shots(shots, 30.0) - 30.0) < 0.5   # follows the recording length


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok", name)
