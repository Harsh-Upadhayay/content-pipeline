"""Reading the agent's moment files back into absolute, padded moments."""
from __future__ import annotations

import json

from .config import D, PAD


def ts(value) -> float:
    """'MM:SS', 'H:MM:SS' or a number -> seconds."""
    if isinstance(value, (int, float)):
        return float(value)
    parts = [float(p) for p in str(value).strip().split(":")]
    secs = 0.0
    for p in parts:
        secs = secs * 60 + p
    return secs


def load_moments(s: str) -> list[dict] | None:
    pj = D["proxy"] / s / "parts.json"
    if not pj.exists():
        return None
    parts = json.loads(pj.read_text())["parts"]
    out = []
    for p in parts:
        mj = D["moments"] / s / p["part"].replace(".mp4", ".json")
        if not mj.exists():
            return None  # agent hasn't finished this session yet
        data = json.loads(mj.read_text())
        for m in data.get("moments", []):
            try:
                start, end = ts(m["start"]) + p["offset"], ts(m["end"]) + p["offset"]
            except (KeyError, ValueError):
                continue
            if end - start < 3:
                continue
            try:
                peak = ts(m["peak"]) + p["offset"] if m.get("peak") not in (None, "") else None
            except ValueError:
                peak = None
            m = dict(m, start=max(0.0, start - PAD), end=end + PAD, session=s, peak=peak,
                     score=int(m.get("score", 0)),
                     mode=m.get("mode") or data.get("category", "freeroam"))
            out.append(m)
    return sorted(out, key=lambda m: m["start"])
