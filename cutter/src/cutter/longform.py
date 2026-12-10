"""Step 4: the weekly long-form best-of, built from the pool."""
from __future__ import annotations

import datetime as dt
import json
import shutil

from .config import D, GAME, LONGFORM_MINUTES
from .compose import sidecar
from .media import run


def weekly_longform() -> None:
    last_week = (dt.date.today() - dt.timedelta(days=7)).isocalendar()
    tag = f"{last_week[0]}-W{last_week[1]:02d}"
    marker = D["state"] / f"week-{tag}.done"
    # Wait until Wednesday so late-week sessions have had two nights to be analysed;
    # marking the week done earlier would silently drop them from the best-of.
    if marker.exists() or dt.date.today().weekday() < 2:
        return
    clips = []
    for meta in D["pool"].glob("*.json"):
        clip = meta.with_suffix(".mp4")
        week = dt.date.fromtimestamp(meta.stat().st_mtime).isocalendar()[:2]
        if clip.exists() and week == last_week[:2]:
            clips.append((json.loads(meta.read_text()), clip, meta))
    picked, total = [], 0.0
    for m, clip, meta in sorted(clips, key=lambda c: -c[0]["score"]):
        if total >= LONGFORM_MINUTES * 60:
            break
        picked.append((m, clip, meta))
        total += m["end"] - m["start"]
    if total >= 300:  # under 5 minutes isn't worth a long video
        picked.sort(key=lambda c: (c[0]["session"], c[0]["start"]))
        if picked[0][0].get("graphic_open"):
            safe = next((c for c in picked if not c[0].get("graphic_open")), None)
            if safe:
                picked.remove(safe)
                picked.insert(0, safe)
        work = D["work"] / f"week-{tag}"
        work.mkdir(parents=True, exist_ok=True)
        # Pool clips were all encoded by cut() with identical settings, so they
        # concatenate with a stream copy, no re-encode.
        (work / "list.txt").write_text("\n".join(f"file '{c[1]}'" for c in picked))
        dst = D["ready"] / "longform" / f"{tag}.mp4"
        dst.parent.mkdir(parents=True, exist_ok=True)
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "list.txt"),
             "-c", "copy", "-movflags", "+faststart", str(work / "out.mp4")])
        shutil.move(work / "out.mp4", dst)
        shutil.rmtree(work, ignore_errors=True)
        sidecar(dst, "longform", f"{GAME} best moments of the week ({tag})", [c[0] for c in picked])
    for _, clip, meta in clips:  # that week's pool has done its job
        clip.unlink(missing_ok=True)
        meta.unlink(missing_ok=True)
    marker.touch()
