"""The YouTube watcher against a fake yt-dlp: live detection, end of stream,
waiting for processing, and the VOD landing in raw/."""
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from cutter import youtube

FAKE = """#!/bin/sh
# Fake yt-dlp. $FAKE_DIR/live holds what the /live page says ("<id> is_live" or
# nothing), $FAKE_DIR/vod what the watch page says; a download copies sample.mp4.
url=""; out=""
while [ $# -gt 0 ]; do
  case "$1" in -o) out="$2"; shift ;; https://*) url="$1" ;; esac
  shift
done
case "$url" in
  */live) [ -s "$FAKE_DIR/live" ] || { echo "ERROR: not currently live" >&2; exit 1; }
          cat "$FAKE_DIR/live" ;;
  *watch*) if [ -n "$out" ]; then cp "$FAKE_DIR/sample.mp4" "$(echo "$out" | sed 's/%(ext)s/mp4/')"
           else echo "$(echo "$url" | sed 's/.*v=//') $(cat "$FAKE_DIR/vod")"; fi ;;
esac
"""


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Watcher(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.fake = self.root / "fake"
        self.fake.mkdir()
        D = {k: self.root / k for k in ("raw", "state", "work")}
        for p in D.values():
            p.mkdir()
        script = self.fake / "yt-dlp"
        script.write_text(FAKE)
        script.chmod(0o755)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=30:duration=70",
                        "-f", "lavfi", "-i", "sine=duration=70", "-c:v", "libx264", "-preset", "ultrafast",
                        "-c:a", "aac", "-shortest", str(self.fake / "sample.mp4")], check=True)
        os.environ["FAKE_DIR"] = str(self.fake)
        self.saved = {k: getattr(youtube, k) for k in ("D", "STATE", "LIVE", "ATTENTION", "YTDLP", "CHANNEL")}
        youtube.D, youtube.YTDLP, youtube.CHANNEL = D, str(script), "https://www.youtube.com/channel/UCtest"
        youtube.STATE, youtube.LIVE, youtube.ATTENTION = (D["state"] / "youtube.json", D["state"] / "live.json",
                                                          D["state"] / "attention.txt")
        self.D = D

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(youtube, k, v)
        shutil.rmtree(self.root, ignore_errors=True)

    def say(self, live="", vod=""):
        (self.fake / "live").write_text(live)
        (self.fake / "vod").write_text(vod)

    def run_until_idle(self, state, dl, now):
        youtube.run_once(state, dl, now)
        while dl.proc is not None:
            dl.proc.wait()
            youtube.run_once(state, dl, now)

    def test_stream_to_raw_session(self):
        state, dl, t = youtube.load(), youtube.Downloader(), time.time()

        self.say(live="abc123 is_live")
        youtube.run_once(state, dl, t)
        session = state["streams"]["abc123"]["session"]
        self.assertTrue(youtube.LIVE.exists())

        # One missed poll is a blip; the stream is still live.
        self.say()
        youtube.run_once(state, dl, t + 20)
        self.assertEqual(state["streams"]["abc123"]["status"], "live")
        youtube.run_once(state, dl, t + 40)
        self.assertEqual(state["streams"]["abc123"]["status"], "ended")
        self.assertFalse(youtube.LIVE.exists())

        # Still processing: nothing downloaded yet.
        self.say(vod="post_live")
        youtube.run_once(state, dl, t + 60)
        self.assertIsNone(dl.proc)

        # Processed: downloaded into raw/ and the state survives a reload.
        self.say(vod="was_live")
        self.run_until_idle(state, dl, t + 60 + youtube.VOD_CHECK_SECONDS + 1)
        self.assertTrue((self.D["raw"] / f"{session}.mp4").exists())
        self.assertEqual(youtube.load()["streams"]["abc123"]["status"], "downloaded")
        self.assertEqual(list(self.D["work"].iterdir()), [])

    def test_vod_that_never_appears_is_flagged(self):
        state, dl, t = youtube.load(), youtube.Downloader(), time.time()
        state["streams"]["gone1"] = {"session": "s", "started": t, "status": "ended", "ended": t, "checked": 0}
        self.say(vod="post_live")
        youtube.run_once(state, dl, t + youtube.VOD_GIVE_UP_DAYS * 86400 + 1)
        self.assertEqual(state["streams"]["gone1"]["status"], "failed")
        self.assertIn("gone1", youtube.ATTENTION.read_text())


if __name__ == "__main__":
    unittest.main()
