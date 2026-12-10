"""End to end with real ffmpeg on a short synthetic broadcast. Slow (~1 min)."""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

from pathlib import Path

ROOT = Path(tempfile.mkdtemp())
D = {k: ROOT / k for k in ("incoming", "raw", "proxy", "moments", "ready", "pool", "state")}
SRC = str(Path(__file__).resolve().parent.parent / "src")


def main() -> int:
    """One CronJob run, as its own process, the way the cluster runs it."""
    env = {**os.environ, "ROOT": str(ROOT), "PART_MINUTES": "2", "IDLE_SECONDS": "0", "PYTHONPATH": SRC}
    return subprocess.run(["python3", "-m", "cutter"], env=env).returncode


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Pipeline(unittest.TestCase):
    def test_broadcast_to_videos(self):
        for p in D.values():
            p.mkdir(parents=True, exist_ok=True)
        flv = D["incoming"] / "key-20261210-130000.flv"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:duration=200",
                        "-f", "lavfi", "-i", "sine=duration=200", "-c:v", "libx264", "-preset", "ultrafast",
                        "-c:a", "aac", "-f", "flv", str(flv)], check=True)
        os.utime(flv, (time.time() - 3600,) * 2)

        self.assertEqual(main(), 0)  # remux + proxies, then waits for moments
        s = "20261210-130000"
        parts = json.loads((D["proxy"] / s / "parts.json").read_text())["parts"]
        self.assertEqual([p["part"] for p in parts], ["part-00.mp4", "part-01.mp4"])
        self.assertFalse(flv.exists())

        # What the agent would write from Gemini's answers.
        (D["moments"] / s / "part-00.json").write_text(json.dumps({"category": "mixed", "moments": [
            {"start": "00:02", "end": "00:40", "mode": "freeroam", "score": 9, "title": "Big jump"},
            {"start": "00:41", "end": "01:59", "mode": "freeroam", "score": 7, "title": "Chase"},
            {"start": "00:00", "end": "00:04", "mode": "story", "score": 9, "spoiler": True}]}))
        (D["moments"] / s / "part-01.json").write_text(json.dumps({"category": "story", "moments": [
            {"start": "00:00", "end": "01:10", "score": 5, "title": "Mission", "graphic_open": True}]}))

        self.assertEqual(main(), 0)
        shorts = sorted((D["ready"] / "shorts").glob("*.mp4"))
        self.assertEqual(len(shorts), 2)  # score >= 7, not spoiler
        self.assertTrue((D["ready"] / "freeroam" / f"{s}.mp4").exists())
        self.assertFalse((D["ready"] / "story").exists())  # under 180 s of story
        self.assertFalse((D["raw"] / f"{s}.mp4").exists())  # raw deleted once cut
        self.assertTrue((D["state"] / f"cut-{s}.done").exists())
        self.assertEqual(len(list(D["pool"].glob("*.mp4"))), 2)
        sidecar = json.loads(shorts[0].with_suffix(".json").read_text())
        self.assertEqual(sidecar["kind"], "short")


if __name__ == "__main__":
    unittest.main()
