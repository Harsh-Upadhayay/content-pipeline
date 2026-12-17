"""YouTube capture: the console streams publicly to YouTube, and this watcher turns
each stream into a raw session for the cutter.

  1. Every POLL_SECONDS it asks the channel's /live page whether it is live.
     A new live video becomes a session, named by when it was first seen, and
     state/live.json names it while the stream lasts (the face-camera recorder
     reads that file).
  2. After two polls in a row that are not live, the stream counts as ended.
  3. Once YouTube has finished processing the VOD (live_status "was_live"),
     yt-dlp downloads it, H.264/AAC preferred so the cutter can stream-copy it
     like the old RTMP recordings, into raw/<session>.mp4. From there the
     cutter's usual steps take over.

No API key: yt-dlp reads the public pages. Run with `python3 -m cutter.youtube`.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .config import D
from .media import duration, log, write_json

CHANNEL = os.environ.get("YT_CHANNEL_URL", "").rstrip("/")
YTDLP = os.environ.get("YTDLP", "yt-dlp")
POLL_SECONDS = float(os.environ.get("POLL_SECONDS", "20"))
VOD_CHECK_SECONDS = float(os.environ.get("VOD_CHECK_SECONDS", "600"))
VOD_GIVE_UP_DAYS = float(os.environ.get("VOD_GIVE_UP_DAYS", "3"))
ENDED_AFTER_MISSES = 2
# H.264 + AAC first: the same codecs the PS5 sent over RTMP, so copy cuts and
# joins keep working. Anything else only if YouTube has no H.264 rendition.
FORMAT = os.environ.get(
    "YT_FORMAT",
    "bv*[vcodec^=avc1][height<=1080]+ba[acodec^=mp4a]/b[vcodec^=avc1]/bv*[height<=1080]+ba/b")
# yt-dlp needs a JavaScript runtime for YouTube; the image ships Node.
BASE = ["--js-runtimes", "node", "--no-warnings", "--no-progress"]

STATE = D["state"] / "youtube.json"
LIVE = D["state"] / "live.json"
ATTENTION = D["state"] / "attention.txt"


def load() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"streams": {}, "current": None, "misses": 0}


def attention(msg: str) -> None:
    with ATTENTION.open("a") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M')} youtube: {msg}\n")
    log(msg)


def probe(url: str) -> tuple[str, str] | None:
    """(video id, live_status) for url, or None when yt-dlp finds nothing there
    (the /live page of a channel that is not live is an error to yt-dlp)."""
    r = subprocess.run([YTDLP, *BASE, "--skip-download", "--print", "%(id)s %(live_status)s", url],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0 or not r.stdout.strip():
        return None
    vid, _, status = r.stdout.strip().splitlines()[-1].partition(" ")
    return vid, status


def poll_live(state: dict, now: float) -> None:
    """Steps 1 and 2: track which stream, if any, is live right now."""
    found = probe(f"{CHANNEL}/live")
    if found and found[1] == "is_live":
        vid = found[0]
        s = state["streams"].get(vid)
        if s is None:
            session = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
            s = state["streams"][vid] = {"session": session, "started": now, "status": "live"}
            log(f"{session}: live on YouTube ({vid})")
        elif s["status"] == "ended":  # a blip that outlasted two polls; same stream
            s["status"] = "live"
        state["current"], state["misses"] = vid, 0
        write_json(LIVE, {"session": s["session"], "video_id": vid, "started": s["started"]})
        return
    if state["current"] is None:
        return
    state["misses"] += 1
    if state["misses"] >= ENDED_AFTER_MISSES:
        s = state["streams"][state["current"]]
        s.update(status="ended", ended=now, checked=0)
        log(f"{s['session']}: stream ended")
        state["current"], state["misses"] = None, 0
        LIVE.unlink(missing_ok=True)


class Downloader:
    """Step 3, one VOD at a time, in the background so polling never pauses."""

    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.vid: str | None = None

    def tick(self, state: dict, now: float) -> None:
        if self.proc is not None:
            if self.proc.poll() is None:
                return
            self.finish(state, self.proc.returncode)
        for vid, s in state["streams"].items():
            if s["status"] != "ended" or now - s.get("checked", 0) < VOD_CHECK_SECONDS:
                continue
            s["checked"] = now
            found = probe(f"https://www.youtube.com/watch?v={vid}")
            if found and found[1] == "was_live":
                self.start(vid, s)
                return
            if now - s["ended"] > VOD_GIVE_UP_DAYS * 86400:
                s["status"] = "failed"
                attention(f"{s['session']}: VOD {vid} never became downloadable"
                          f" (last status: {found[1] if found else 'not found'}); skipped")

    def start(self, vid: str, s: dict) -> None:
        out = D["work"] / f"yt-{s['session']}.%(ext)s"
        log(f"{s['session']}: downloading VOD {vid}")
        self.vid, s["status"] = vid, "downloading"
        # stderr to a file, not a pipe: a long download could fill a pipe and stall.
        with (D["work"] / f"yt-{s['session']}.log").open("wb") as err:
            self.proc = subprocess.Popen(
                [YTDLP, *BASE, "-f", FORMAT, "--merge-output-format", "mp4", "--no-part",
                 "-o", str(out), f"https://www.youtube.com/watch?v={vid}"],
                stdout=subprocess.DEVNULL, stderr=err)

    def finish(self, state: dict, code: int) -> None:
        s = state["streams"][self.vid]
        tmp = D["work"] / f"yt-{s['session']}.mp4"
        errlog = D["work"] / f"yt-{s['session']}.log"
        err = errlog.read_text(errors="replace")[-500:] if errlog.exists() else ""
        errlog.unlink(missing_ok=True)
        self.proc, self.vid = None, None
        if code != 0 or not tmp.exists():
            s["status"] = "ended"  # retried at the next VOD check
            log(f"{s['session']}: VOD download failed, will retry: {err}")
            for p in D["work"].glob(f"yt-{s['session']}.*"):
                p.unlink(missing_ok=True)
            return
        if duration(tmp) < 60:
            log(f"{s['session']}: under a minute, discarding (accidental stream)")
            tmp.unlink()
            s["status"] = "discarded"
            return
        shutil.move(tmp, D["raw"] / f"{s['session']}.mp4")
        s["status"] = "downloaded"
        log(f"{s['session']}: VOD saved as raw/{s['session']}.mp4")


def prune(state: dict, now: float) -> None:
    """Forget finished streams after 30 days so the state file stays small."""
    for vid in [v for v, s in state["streams"].items()
                if s["status"] in ("downloaded", "discarded", "failed")
                and now - s.get("ended", s["started"]) > 30 * 86400]:
        del state["streams"][vid]


def recover(state: dict) -> None:
    """A restart mid-download leaves a stream marked downloading: retry it."""
    for s in state["streams"].values():
        if s["status"] == "downloading":
            s["status"] = "ended"
            s["checked"] = 0


def run_once(state: dict, dl: Downloader, now: float) -> None:
    poll_live(state, now)
    dl.tick(state, now)
    prune(state, now)
    write_json(STATE, state)


def main() -> int:
    if not CHANNEL:
        log("YT_CHANNEL_URL is not set")
        return 2
    for p in D.values():
        p.mkdir(parents=True, exist_ok=True)
    state, dl = load(), Downloader()
    recover(state)
    while True:
        try:
            run_once(state, dl, time.time())
        except (subprocess.SubprocessError, OSError) as e:
            log(f"poll failed: {e}")
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    sys.exit(main())
