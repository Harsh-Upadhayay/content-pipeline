"""ffmpeg and ffprobe helpers, plus small file utilities."""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path


def log(msg: str) -> None:
    print(f"[cutter] {time.strftime('%Y-%m-%d %H:%M:%S')} {msg}", flush=True)


def run(cmd: list[str]) -> None:
    log("$ " + " ".join(cmd[:6]) + (" ..." if len(cmd) > 6 else ""))
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], check=True, capture_output=True, text=True)
    return float(out.stdout.strip())


def write_json(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)


def cut(src: Path, start: float, end: float, dst: Path, vertical: bool = False) -> None:
    """Re-encode one segment to a uniform 1080p30 H.264 so segments concat cleanly."""
    vf = ("crop=ih*9/16:ih,scale=1080:1920" if vertical else "scale=-2:1080") + ",fps=30"
    run(["ffmpeg", "-y", "-ss", f"{start:.2f}", "-i", str(src), "-t", f"{end - start:.2f}",
         "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(dst)])
