"""Step 3: moments to finished videos (shorts, story episodes, free-roam
compilations) and the pool of best clips for the weekly long-form."""
from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

from .config import (D, FREEROAM_MIN_SCORE, GAME, POOL_MIN_SCORE, SHORT_MIN_SCORE,
                     STORY_MIN_SCORE)
from .media import cut, log, run, write_json
from .moments import load_moments


def compile_video(moments: list[dict], dst: Path) -> bool:
    """Cut each moment and concatenate. A graphic opener is moved later."""
    if not moments:
        return False
    if moments[0].get("graphic_open"):
        safe = [m for m in moments if not m.get("graphic_open")]
        if not safe:
            return False
        moments = [safe[0]] + [m for m in moments if m is not safe[0]]
    work = D["work"] / dst.stem
    work.mkdir(parents=True, exist_ok=True)
    listing = []
    for i, m in enumerate(moments):
        seg = work / f"{i:03d}.mp4"
        cut(D["raw"] / f"{m['session']}.mp4", m["start"], m["end"], seg)
        listing.append(f"file '{seg}'")
    (work / "list.txt").write_text("\n".join(listing))
    tmp = work / "out.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "list.txt"),
         "-c", "copy", "-movflags", "+faststart", str(tmp)])
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(tmp, dst)
    shutil.rmtree(work, ignore_errors=True)
    return True


def sidecar(dst: Path, kind: str, title: str, moments: list[dict]) -> None:
    write_json(dst.with_suffix(".json"), {
        "kind": kind, "title": title[:95],
        "types": sorted({m.get("type", "other") for m in moments}),
        "moment_titles": [m.get("title", "") for m in moments if not m.get("spoiler")][:10],
        "created": dt.datetime.now().isoformat(timespec="seconds"),
    })


def cut_session(s: str, moments: list[dict]) -> None:
    raw = D["raw"] / f"{s}.mp4"
    # Shorts: one strong, spoiler-free, non-graphic-opening moment each, 15–59 s.
    for i, m in enumerate(x for x in moments if x["score"] >= SHORT_MIN_SCORE
                          and not x.get("spoiler") and not x.get("graphic_open")):
        end = min(m["end"], m["start"] + 59)
        if end - m["start"] < 15:
            end = m["start"] + 15
        dst = D["ready"] / "shorts" / f"{s}-{i:02d}.mp4"
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            cut(raw, m["start"], end, dst, vertical=True)
            sidecar(dst, "short", m.get("title", f"{GAME} moment"), [m])
    # Story episode: the session's story gameplay in order, cutscenes included in
    # context. The ending/spoiler moments are dropped entirely (Rockstar policy).
    story = [m for m in moments if m["mode"] == "story" and m["score"] >= STORY_MIN_SCORE
             and not m.get("spoiler")]
    if sum(m["end"] - m["start"] for m in story) >= 180:
        dst = D["ready"] / "story" / f"{s}.mp4"
        if not dst.exists() and compile_video(story, dst):
            sidecar(dst, "story", f"{GAME} story playthrough, session {s[:8]}", story)
    # Free-roam compilation: the session's best free-roam moments.
    fr = [m for m in moments if m["mode"] == "freeroam" and m["score"] >= FREEROAM_MIN_SCORE]
    if sum(m["end"] - m["start"] for m in fr) >= 120:
        dst = D["ready"] / "freeroam" / f"{s}.mp4"
        if not dst.exists() and compile_video(fr, dst):
            top = max(fr, key=lambda m: m["score"])
            sidecar(dst, "freeroam", f"{GAME} free roam: {top.get('title', 'best moments')}", fr)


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
    for pj in sorted(D["proxy"].glob("*/parts.json")):
        s = pj.parent.name
        if (D["state"] / f"cut-{s}.done").exists():
            continue
        moments = load_moments(s)
        if moments is None:
            continue
        cut_session(s, moments)
        save_pool(s, moments)
        (D["state"] / f"cut-{s}.done").touch()
        # Everything derived from this session now exists; drop the heavy inputs.
        shutil.rmtree(pj.parent, ignore_errors=True)
        (D["raw"] / f"{s}.mp4").unlink(missing_ok=True)
        log(f"{s}: cut {len(moments)} moments, raw session deleted")
