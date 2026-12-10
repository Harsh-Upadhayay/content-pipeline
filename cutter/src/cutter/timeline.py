"""The whole-recording map Gemini returns: segments that cover the session, each
labelled story (with its mission), freeroam or dead time."""
from __future__ import annotations

import json
import re

from .config import D, PAD
from .moments import ts

KINDS = ("story", "freeroam", "dead")


def mission_key(name: str) -> str:
    """'Hamlet Correctional ' and 'hamlet-correctional' are the same mission."""
    return re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")


def load_segments(s: str) -> list[dict]:
    """Absolute, sorted, merged segments of session s. Assumes every part's file
    exists (load_moments has already checked). Older files have no segments."""
    parts = json.loads((D["proxy"] / s / "parts.json").read_text())["parts"]
    out: list[dict] = []
    for p in parts:
        data = json.loads((D["moments"] / s / p["part"].replace(".mp4", ".json")).read_text())
        for g in data.get("segments", []):
            try:
                start, end = ts(g["start"]) + p["offset"], ts(g["end"]) + p["offset"]
            except (KeyError, ValueError):
                continue
            kind = g.get("kind") if g.get("kind") in KINDS else "dead"
            if end - start < 1:
                continue
            out.append({"start": start, "end": end, "kind": kind, "session": s,
                        "mission": (g.get("mission") or "").strip() if kind == "story" else "",
                        "outcome": g.get("outcome") if g.get("outcome") in ("passed", "failed") else ""})
    out.sort(key=lambda g: g["start"])
    _name_unlabelled_story(out)
    return _merge(out)


def _name_unlabelled_story(segs: list[dict]) -> None:
    """A story stretch Gemini couldn't name belongs to the nearest named one."""
    named = [g for g in segs if g["kind"] == "story" and g["mission"]]
    for g in segs:
        if g["kind"] == "story" and not g["mission"] and named:
            g["mission"] = min(named, key=lambda n: min(abs(n["start"] - g["end"]),
                                                        abs(g["start"] - n["end"])))["mission"]


def _merge(segs: list[dict]) -> list[dict]:
    """Join touching segments of the same kind and mission (a mission split across
    two proxy parts comes back as two segments)."""
    out: list[dict] = []
    for g in segs:
        last = out[-1] if out else None
        if (last and last["kind"] == g["kind"] and mission_key(last["mission"]) == mission_key(g["mission"])
                and g["start"] - last["end"] <= 2 * PAD and not last["outcome"]):
            last["end"] = max(last["end"], g["end"])
            last["outcome"] = g["outcome"]
        else:
            out.append(dict(g))
    return out


def story_attempts(segs: list[dict]) -> tuple[dict[str, list[dict]], set[str]]:
    """Story segments by mission, without failed attempts: everything of a mission
    up to and including a segment that ends in "failed" is dropped (a retry
    starts the mission over). Also returns the missions that failed here, whose
    footage shelved by earlier broadcasts belonged to the failed attempt."""
    by: dict[str, list[dict]] = {}
    failed: set[str] = set()
    for g in segs:
        if g["kind"] != "story":
            continue
        k = mission_key(g["mission"]) or f"untitled-{g['session']}"
        by.setdefault(k, []).append(g)
        if g["outcome"] == "failed":
            by[k] = []
            failed.add(k)
    return {k: v for k, v in by.items() if v}, failed
