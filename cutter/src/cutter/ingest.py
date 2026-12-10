"""Steps 1 and 2: finished broadcasts to raw MP4, then Gemini-sized proxy parts."""
from __future__ import annotations

import re
import shutil
import time

from .config import D, IDLE_SECONDS, PART_MINUTES
from .media import duration, log, run, write_json


def remux_finished() -> None:
    for flv in sorted(D["incoming"].glob("*.flv")):
        if time.time() - flv.stat().st_mtime < IDLE_SECONDS:
            continue  # still being written by an active broadcast
        session = re.sub(r"[^A-Za-z0-9_-]", "", flv.stem.split("-", 1)[-1]) or flv.stem
        out = D["raw"] / f"{session}.mp4"
        if not out.exists():
            tmp = D["work"] / f"{session}.mp4"
            # Stream copy: the PS5 already sent H.264/AAC, so this is a container
            # change only — seconds, lossless.
            run(["ffmpeg", "-y", "-i", str(flv), "-c", "copy", "-movflags", "+faststart", str(tmp)])
            shutil.move(tmp, out)
        if duration(out) < 60:
            log(f"{session}: under a minute, discarding (accidental broadcast)")
            out.unlink()
        flv.unlink()


def make_proxies() -> None:
    for raw in sorted(D["raw"].glob("*.mp4")):
        s = raw.stem
        pdir = D["proxy"] / s
        if (pdir / "parts.json").exists() or (D["state"] / f"cut-{s}.done").exists():
            continue
        pdir.mkdir(parents=True, exist_ok=True)
        total, seg, offsets = duration(raw), PART_MINUTES * 60, []
        for i, start in enumerate(range(0, int(total) + 1, seg)):
            part = pdir / f"part-{i:02d}.mp4"
            # 720p30 at ~1.5 Mbit/s keeps a 55-minute part near 700 MB, well under
            # the Gemini app's 2 GB file limit, and is plenty for spotting moments.
            run(["ffmpeg", "-y", "-ss", str(start), "-i", str(raw), "-t", str(seg),
                 "-vf", "scale=-2:720,fps=30", "-c:v", "libx264", "-preset", "veryfast",
                 "-b:v", "1500k", "-c:a", "aac", "-b:a", "96k", str(part)])
            offsets.append({"part": part.name, "offset": start})
        write_json(pdir / "parts.json", {"session": s, "parts": offsets})
        (D["moments"] / s).mkdir(parents=True, exist_ok=True)
        log(f"{s}: {len(offsets)} proxy part(s) ready for analysis")
