"""Face camera: record the tablet's camera stream while the channel is live.

The tablet serves its front camera and mic as RTSP all the time (IP Camera app).
This loop records it only while state/live.json exists, which the YouTube
watcher writes while a stream is live. Recording is a stream copy into 5-minute
MKV pieces named by wall-clock start time, under facecam/<session>/, so a Wi-Fi
drop costs seconds rather than the session and alignment can place every piece.

While idle it probes the stream every HEALTH_SECONDS and writes to
attention.txt after 3 failures in a row, so a dead tablet is noticed before the
next session rather than after. Run with `python3 -m cutter.facecam`.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time

from .config import ROOT
from .media import log

URL = os.environ.get("TABCAM_URL", "")
STATE = ROOT / "state"
LIVE = STATE / "live.json"
ATTENTION = STATE / "attention.txt"
OUT = ROOT / "facecam"
TICK_SECONDS = float(os.environ.get("FACECAM_TICK_SECONDS", "5"))
HEALTH_SECONDS = float(os.environ.get("FACECAM_HEALTH_SECONDS", "600"))
SEGMENT_SECONDS = int(os.environ.get("FACECAM_SEGMENT_SECONDS", "300"))
HEALTH_FAILS = 3


def redact(text: str) -> str:
    """Never log the stream's password."""
    return text.replace(URL, "<tabcam>") if URL else text


def attention(msg: str) -> None:
    with ATTENTION.open("a") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M')} facecam: {msg}\n")
    log(msg)


def live_session() -> str | None:
    try:
        return json.loads(LIVE.read_text())["session"]
    except (OSError, ValueError, KeyError):
        return None


def recorder(session: str) -> subprocess.Popen:
    out = OUT / session
    out.mkdir(parents=True, exist_ok=True)
    # stderr to a file: a pipe nobody reads could fill over a 3-hour session.
    with (out / "recorder.log").open("ab") as err:
        return subprocess.Popen(
            ["ffmpeg", "-nostdin", "-loglevel", "error", "-rtsp_transport", "tcp", "-timeout", "10000000",
             "-i", URL, "-map", "0", "-c", "copy",
             "-f", "segment", "-segment_time", str(SEGMENT_SECONDS), "-segment_format", "matroska",
             "-reset_timestamps", "1", "-strftime", "1", str(out / "%Y%m%d-%H%M%S.mkv")],
            stdout=subprocess.DEVNULL, stderr=err)


def stop(proc: subprocess.Popen) -> None:
    """SIGINT lets ffmpeg close the current piece cleanly."""
    proc.send_signal(signal.SIGINT)
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def healthy() -> bool:
    r = subprocess.run(["ffprobe", "-v", "error", "-rtsp_transport", "tcp", "-timeout", "10000000",
                        "-show_entries", "stream=codec_type", "-of", "csv=p=0", URL],
                       capture_output=True, text=True, timeout=60)
    return r.returncode == 0 and "video" in r.stdout


class Loop:
    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.session: str | None = None
        self.last_health = 0.0
        self.fails = 0

    def tick(self, now: float) -> None:
        want = live_session()
        if self.proc is not None and (want != self.session or self.proc.poll() is not None):
            if self.proc.poll() is None:
                stop(self.proc)
                (OUT / self.session / "recorder.log").unlink(missing_ok=True)
                log(f"{self.session}: face camera recording stopped")
            else:
                errlog = OUT / self.session / "recorder.log"
                err = errlog.read_text(errors="replace")[-300:] if errlog.exists() else ""
                errlog.unlink(missing_ok=True)  # may hold the stream URL with its password
                log(f"{self.session}: face camera recorder exited ({self.proc.returncode}): {redact(err)}")
            self.proc = None
        if want and self.proc is None:
            self.session, self.proc = want, recorder(want)
            log(f"{want}: face camera recording")
            return
        if not want and now - self.last_health >= HEALTH_SECONDS:
            self.last_health = now
            try:
                ok = healthy()
            except subprocess.TimeoutExpired:
                ok = False
            self.fails = 0 if ok else self.fails + 1
            if self.fails == HEALTH_FAILS:
                attention("the tablet's camera stream has not answered for 30 minutes; check the "
                          "tablet is on, on Wi-Fi and running IP Camera")


def main() -> int:
    if not URL:
        # Not an error loop: the tabcam-url Secret is created once, by hand.
        log("TABCAM_URL is not set; idle until the tabcam Secret exists and the pod restarts")
        while True:
            time.sleep(3600)
    for p in (STATE, OUT):
        p.mkdir(parents=True, exist_ok=True)
    loop = Loop()
    signal.signal(signal.SIGTERM, lambda *_: (loop.proc and stop(loop.proc), sys.exit(0)))
    while True:
        try:
            loop.tick(time.time())
        except (subprocess.SubprocessError, OSError) as e:
            log(f"facecam tick failed: {redact(str(e))}")
        time.sleep(TICK_SECONDS)


if __name__ == "__main__":
    sys.exit(main())
