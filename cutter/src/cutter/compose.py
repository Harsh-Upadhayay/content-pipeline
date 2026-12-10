"""Step 3: moments to shorts and the pool of best clips for the weekly long-form,
and the session's full story and free-roam footage onto the shelf (shelf.py)."""
from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

from .config import D, GAME, POOL_MIN_SCORE, SHORT_LEAD, SHORT_MIN_SCORE
from .media import cut, log, write_json
from .moments import load_moments


def sidecar(dst: Path, kind: str, title: str, moments: list[dict]) -> None:
    write_json(dst.with_suffix(".json"), {
        "kind": kind, "title": title[:95],
        "types": sorted({m.get("type", "other") for m in moments}),
        "moment_titles": [m.get("title", "") for m in moments if not m.get("spoiler")][:10],
        "created": dt.datetime.now().isoformat(timespec="seconds"),
    })


def short_window(m: dict) -> tuple[float, float]:
    """15-59 s around the moment's peak, so a short opens on the action rather
    than on the drive up to it."""
    start, end = m["start"], m["end"]
    if m.get("peak") is not None and start <= m["peak"] <= end:
        start = max(start, m["peak"] - SHORT_LEAD)
    end = min(end, start + 59)
    if end - start < 15:
        end = start + 15
    return start, end


def cut_shorts(s: str, moments: list[dict]) -> None:
    """One strong moment each. Never spoilers, never a graphic opening, never a
    cutscene on its own (Rockstar removes isolated cinematics)."""
    raw = D["raw"] / f"{s}.mp4"
    picks = [x for x in moments if x["score"] >= SHORT_MIN_SCORE and not x.get("spoiler")
             and not x.get("graphic_open") and x.get("type") != "cutscene"]
    for i, m in enumerate(picks):
        dst = D["ready"] / "shorts" / f"{s}-{i:02d}.mp4"
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            start, end = short_window(m)
            # Story scenes keep the whole frame (subtitles, two characters); free
            # roam fills the screen with the middle of the picture.
            cut(raw, start, end, dst, vertical="fit" if m.get("mode") == "story" else "crop")
            sidecar(dst, "short", m.get("title", f"{GAME} moment"), [m])


def save_pool(s: str, moments: list[dict]) -> None:
    """Keep this session's best moments as finished 1080p clips for the weekly
    best-of, so the multi-GB raw session can be deleted right away."""
    best = [m for m in moments if m["score"] >= POOL_MIN_SCORE and not m.get("spoiler")]
    for i, m in enumerate(sorted(best, key=lambda m: -m["score"])[:12]):
        dst = D["pool"] / f"{s}-{i:02d}.mp4"
        if not dst.exists():
            cut(D["raw"] / f"{s}.mp4", m["start"], m["end"], dst)
            write_json(dst.with_suffix(".json"), m)


def cut_ready_sessions() -> None:
    from .shelf import shelve_session  # shelf imports sidecar from here
    from .timeline import load_segments
    for pj in sorted(D["proxy"].glob("*/parts.json")):
        s = pj.parent.name
        if (D["state"] / f"cut-{s}.done").exists():
            continue
        moments = load_moments(s)
        if moments is None:
            continue
        cut_shorts(s, moments)
        save_pool(s, moments)
        shelve_session(s, load_segments(s), moments)
        (D["state"] / f"cut-{s}.done").touch()
        # Everything derived from this session now exists (finished clips, and
        # its story and free roam on the shelf); drop the heavy inputs.
        shutil.rmtree(pj.parent, ignore_errors=True)
        (D["raw"] / f"{s}.mp4").unlink(missing_ok=True)
        log(f"{s}: cut {len(moments)} moments, shelved its full footage, raw session deleted")
