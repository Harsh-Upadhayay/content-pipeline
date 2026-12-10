"""Full-length videos. Story footage is shelved per mission until the mission is
passed, across as many broadcasts as that takes; free roam is shelved until
there is enough for a video. The raw session can then be deleted at once.

  shelf/story/<mission>/mission.json   {"name", "first_seen", "passed", "pieces"}
  shelf/story/<mission>/<session>-NNN.mp4
  shelf/freeroam/freeroam.json         {"first_seen", "pieces"}
  shelf/freeroam/<session>-NNN.mp4
"""
from __future__ import annotations

import datetime as dt
import json
import shutil
import time
from pathlib import Path

from .config import (D, FREEROAM_HOLD_DAYS, FREEROAM_MIN_MINUTES, FREEROAM_PART_MINUTES, GAME,
                     PAD, STORY_HOLD_DAYS)
from .compose import sidecar
from .media import copy_cut, duration, join, log, write_json
from .timeline import story_attempts

DAY = 86400


def _read(path: Path, default: dict) -> dict:
    return json.loads(path.read_text()) if path.exists() else default


def _shelve(raw: Path, segs: list[dict], folder: Path, index: dict, max_len: float | None = None) -> None:
    """Cut segs from raw into folder (lossless) and list them in index["pieces"].
    Re-running after a crash overwrites the same piece names, so it's idempotent."""
    names = {p["file"] for p in index["pieces"]}
    for i, g in enumerate(segs):
        start, end = max(0.0, g["start"] - PAD), g["end"] + PAD
        step = max_len or (end - start)
        j = 0
        while start < end - 1:
            stop = min(end, start + step)
            name = f"{g['session']}-{i:03d}{j:02d}.mp4"
            copy_cut(raw, start, stop, folder / name)
            if name not in names:
                index["pieces"].append({"file": name, "session": g["session"], "start": start,
                                        "seconds": stop - start})
            start, j = stop, j + 1


def shelve_session(s: str, segs: list[dict], moments: list[dict]) -> None:
    raw = D["raw"] / f"{s}.mp4"
    attempts, failed = story_attempts(segs)
    for key in failed:
        # A failed attempt here makes any footage shelved for this mission by
        # earlier broadcasts part of a failed attempt too. Start the shelf over;
        # this session's kept attempt is shelved again just below.
        shutil.rmtree(D["shelf"] / "story" / key, ignore_errors=True)
    for key, mine in attempts.items():
        folder = D["shelf"] / "story" / key
        folder.mkdir(parents=True, exist_ok=True)
        idx = _read(folder / "mission.json", {"name": mine[0]["mission"] or "Story",
                                             "first_seen": time.time(), "passed": False,
                                             "pieces": [], "moments": []})
        _shelve(raw, mine, folder, idx)
        # A story stretch with no mission name at all can't be matched to a later
        # broadcast, so it goes out on its own straight away.
        idx["passed"] = idx["passed"] or key.startswith("untitled-") or \
            any(g["outcome"] == "passed" for g in mine)
        idx["moments"] += [m.get("title", "") for m in moments if m.get("title") and not m.get("spoiler")
                           and any(g["start"] <= m["start"] < g["end"] for g in mine)]
        write_json(folder / "mission.json", idx)
    fr = [g for g in segs if g["kind"] == "freeroam"]
    if fr:
        folder = D["shelf"] / "freeroam"
        folder.mkdir(parents=True, exist_ok=True)
        idx = _read(folder / "freeroam.json", {"first_seen": time.time(), "pieces": [], "moments": []})
        _shelve(raw, fr, folder, idx, max_len=FREEROAM_PART_MINUTES * 60)
        idx["moments"] += [m.get("title", "") for m in moments if m.get("title")
                           and any(g["start"] <= m["start"] < g["end"] for g in fr)]
        write_json(folder / "freeroam.json", idx)


def _ordered(idx: dict, folder: Path) -> list[Path]:
    pieces = sorted(idx["pieces"], key=lambda p: (p["session"], p["start"]))
    return [folder / p["file"] for p in pieces if (folder / p["file"]).exists()]


def _sidecar(dst: Path, kind: str, title: str, moments: list[str]) -> None:
    sidecar(dst, kind, title, [{"title": t} for t in moments])


def publish_shelf() -> None:
    now = time.time()
    for mj in sorted((D["shelf"] / "story").glob("*/mission.json")):
        folder, idx = mj.parent, json.loads(mj.read_text())
        overdue = now - idx["first_seen"] > STORY_HOLD_DAYS * DAY
        if not (idx["passed"] or overdue):
            continue
        pieces = _ordered(idx, folder)
        if pieces:
            first = min(p["session"] for p in idx["pieces"])
            dst = D["ready"] / "story" / f"{folder.name}-{first}.mp4"
            join(pieces, dst, D["work"] / f"story-{folder.name}")
            label = "full mission" if idx["passed"] else "unfinished"
            _sidecar(dst, "story", f"{GAME}: {idx['name']} ({label})", idx.get("moments", []))
            log(f"story video {dst.name}: {len(pieces)} piece(s), {duration(dst) / 60:.1f} min")
        shutil.rmtree(folder, ignore_errors=True)

    folder = D["shelf"] / "freeroam"
    idx = _read(folder / "freeroam.json", {})
    if not idx.get("pieces"):
        return
    total = sum(p["seconds"] for p in idx["pieces"])
    if total < FREEROAM_MIN_MINUTES * 60 and now - idx["first_seen"] < FREEROAM_HOLD_DAYS * DAY:
        return
    # About FREEROAM_PART_MINUTES per video, split between pieces.
    groups, cur, cur_len = [], [], 0.0
    for p in sorted(idx["pieces"], key=lambda p: (p["session"], p["start"])):
        if cur and cur_len + p["seconds"] > FREEROAM_PART_MINUTES * 60:
            groups.append(cur)
            cur, cur_len = [], 0.0
        cur.append(p)
        cur_len += p["seconds"]
    groups.append(cur)
    first = idx["pieces"][0]["session"]
    day = dt.datetime.fromtimestamp(idx["first_seen"]).strftime("%-d %b %Y")
    for n, g in enumerate(groups, 1):
        files = [folder / p["file"] for p in g if (folder / p["file"]).exists()]
        if not files:
            continue
        dst = D["ready"] / "freeroam" / f"{first}-{n:02d}.mp4"
        join(files, dst, D["work"] / f"freeroam-{n}")
        part = f", part {n}" if len(groups) > 1 else ""
        _sidecar(dst, "freeroam", f"{GAME} free roam ({day}{part})", idx.get("moments", []))
        log(f"free-roam video {dst.name}: {duration(dst) / 60:.1f} min")
    shutil.rmtree(folder, ignore_errors=True)
