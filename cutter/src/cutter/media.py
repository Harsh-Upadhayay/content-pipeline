"""ffmpeg and ffprobe helpers, plus small file utilities."""
from __future__ import annotations

import json
import shutil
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


# 9:16 from a 16:9 game: "crop" keeps the middle (gameplay, where the action is
# centred); "fit" shows the whole frame over a blurred fill, so cutscene subtitles
# and characters at the edges stay in shot.
VERTICAL = {
    "crop": "crop=ih*9/16:ih,scale=1080:1920",
    "fit": ("split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
            "boxblur=20:2[bg];[b]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2"),
}


def cut(src: Path, start: float, end: float, dst: Path, vertical: bool | str = False) -> None:
    """Re-encode one segment to a uniform 1080p30 H.264 so segments concat cleanly.
    vertical: False, True (= "crop") or "fit"."""
    if vertical is True:
        vertical = "crop"
    vf = (VERTICAL[vertical] if vertical else "scale=-2:1080") + ",fps=30"
    run(["ffmpeg", "-y", "-ss", f"{start:.2f}", "-i", str(src), "-t", f"{end - start:.2f}",
         "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(dst)])


def copy_cut(src: Path, start: float, end: float, dst: Path) -> None:
    """Lossless cut for full-length videos: no re-encode, so an hour of footage
    takes seconds and keeps the console's quality. Starts on the keyframe at or
    before start, which the padding around segments absorbs."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.stem + ".part.mp4")
    run(["ffmpeg", "-y", "-ss", f"{start:.2f}", "-i", str(src), "-t", f"{end - start:.2f}",
         "-c", "copy", "-avoid_negative_ts", "make_zero", "-movflags", "+faststart", str(tmp)])
    tmp.replace(dst)


def signature(path: Path) -> str:
    """What has to match for files to join without re-encoding."""
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=codec_name,width,height,r_frame_rate,sample_rate,channels",
                          "-of", "csv=p=0", str(path)], check=True, capture_output=True, text=True)
    return out.stdout.strip()


def join(pieces: list[Path], dst: Path, work: Path) -> None:
    """Concatenate pieces into dst: a stream copy when they share one format
    (the usual case: same console, same broadcast settings), else re-encoded."""
    work.mkdir(parents=True, exist_ok=True)
    if len({signature(p) for p in pieces}) > 1:
        uniform = []
        for i, p in enumerate(pieces):
            u = work / f"u{i:04d}.mp4"
            cut(p, 0, duration(p), u)
            uniform.append(u)
        pieces = uniform
    (work / "list.txt").write_text("\n".join(f"file '{p}'" for p in pieces))
    tmp = work / "out.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "list.txt"),
         "-c", "copy", "-movflags", "+faststart", str(tmp)])
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(tmp, dst)
    shutil.rmtree(work, ignore_errors=True)
