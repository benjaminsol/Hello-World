"""Thin wrapper around the Claude API for JSON-shaped answers.

Auth: `ant auth login` (Claude Console sign-in) or set ANTHROPIC_API_KEY.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

MODEL = os.environ.get("SCRIPTBOT_MODEL", "claude-opus-5-5")


class Refused(RuntimeError):
    pass


def structured(system: str, prompt: str, schema: dict, *, effort: str = "high",
               max_tokens: int = 32000, dry_run_path: Path | None = None) -> dict | None:
    """Ask Claude for JSON matching `schema`. With dry_run_path, save the prompt instead."""
    if dry_run_path:
        dry_run_path.parent.mkdir(parents=True, exist_ok=True)
        dry_run_path.write_text(
            f"# model: {MODEL}\n\n## system\n\n{system}\n\n## user\n\n{prompt}\n\n"
            f"## output schema\n\n```json\n{json.dumps(schema, indent=2)}\n```\n")
        return None

    import anthropic  # imported lazily so collectors work without it installed

    client = anthropic.Anthropic()
    with client.beta.messages.stream(
        model=MODEL,
        max_tokens=max_tokens,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # if a safety classifier declines, retry on the recommended model
        thinking={"type": "adaptive"},
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        system=system,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        msg = stream.get_final_message()

    if msg.stop_reason == "refusal":
        raise Refused(f"Claude declined this request: {getattr(msg, 'stop_details', None)}")
    if msg.stop_reason == "max_tokens":
        raise RuntimeError("Answer was cut off (max_tokens). Ask for fewer scripts per run.")
    text = "".join(b.text for b in msg.content if b.type == "text")
    return json.loads(text)


def obj(props: dict, required: list[str] | None = None) -> dict:
    """JSON schema object helper (structured outputs need additionalProperties false)."""
    return {"type": "object", "properties": props,
            "required": required if required is not None else list(props),
            "additionalProperties": False}


def arr(items: dict) -> dict:
    return {"type": "array", "items": items}


S = {"type": "string"}
I = {"type": "integer"}
