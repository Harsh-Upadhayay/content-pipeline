"""End to end with real ffmpeg on short synthetic broadcasts. Slow (a few minutes)."""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

from pathlib import Path

ROOT = Path(tempfile.mkdtemp())
D = {k: ROOT / k for k in ("incoming", "raw", "proxy", "moments", "ready", "pool", "shelf", "state")}
SRC = str(Path(__file__).resolve().parent.parent / "src")


def main() -> int:
    """One CronJob run, as its own process, the way the cluster runs it."""
    env = {**os.environ, "ROOT": str(ROOT), "PART_MINUTES": "2", "IDLE_SECONDS": "0",
           "FREEROAM_MIN_MINUTES": "0.5", "PYTHONPATH": SRC}
    return subprocess.run(["python3", "-m", "cutter"], env=env).returncode


def broadcast(name: str, seconds: int) -> Path:
    flv = D["incoming"] / f"key-{name}.flv"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc=size=320x240:rate=30:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=duration={seconds}", "-c:v", "libx264", "-preset", "ultrafast",
                    "-g", "30", "-c:a", "aac", "-f", "flv", str(flv)], check=True)
    os.utime(flv, (time.time() - 3600,) * 2)
    return flv


def seg(start, end, kind, mission="", outcome=""):
    return {"start": start, "end": end, "kind": kind, "mission": mission, "outcome": outcome}


def length(path: Path) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(path)], check=True, capture_output=True, text=True).stdout)


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Pipeline(unittest.TestCase):
    def test_broadcasts_to_videos(self):
        for p in D.values():
            p.mkdir(parents=True, exist_ok=True)

        # Broadcast 1: a failed try and a pass of "Ride Along", free roam across
        # the part boundary, and "Bank Job" started but not finished.
        flv = broadcast("20261210-130000", 200)
        self.assertEqual(main(), 0)  # remux + proxies, then waits for the agent
        s1 = "20261210-130000"
        parts = json.loads((D["proxy"] / s1 / "parts.json").read_text())["parts"]
        self.assertEqual([p["part"] for p in parts], ["part-00.mp4", "part-01.mp4"])
        self.assertFalse(flv.exists())

        # What the agent writes from Gemini's answers.
        (D["moments"] / s1 / "part-00.json").write_text(json.dumps({
            "segments": [seg("00:00", "00:10", "dead"), seg("00:10", "00:50", "story", "Ride Along", "failed"),
                         seg("00:50", "01:30", "story", "Ride Along"), seg("01:30", "02:00", "freeroam")],
            "moments": [
                {"start": "01:31", "end": "01:59", "peak": "01:50", "mode": "freeroam", "score": 9, "title": "Big jump"},
                {"start": "00:55", "end": "01:20", "mode": "story", "type": "cutscene", "score": 9, "title": "Scene"},
                {"start": "00:12", "end": "00:30", "mode": "story", "score": 8, "spoiler": True}]}))
        (D["moments"] / s1 / "part-01.json").write_text(json.dumps({
            "segments": [seg("00:00", "00:30", "freeroam"), seg("00:30", "01:00", "story", "ride along", "passed"),
                         seg("01:00", "01:20", "story", "Bank Job")],
            "moments": [{"start": "00:35", "end": "00:58", "mode": "story", "score": 7, "title": "Escape"}]}))
        self.assertEqual(main(), 0)

        shorts = sorted((D["ready"] / "shorts").glob("*.mp4"))
        self.assertEqual(len(shorts), 2)  # not the cutscene, not the spoiler
        self.assertEqual(json.loads(shorts[0].with_suffix(".json").read_text())["title"], "Big jump")
        self.assertAlmostEqual(length(shorts[0]), 16.5, delta=1)  # 6 s before the peak to the padded end
        ride = D["ready"] / "story" / f"ride-along-{s1}.mp4"
        self.assertTrue(ride.exists())
        # 40 s + 30 s of passed attempt, each padded; the failed 40 s is gone.
        self.assertAlmostEqual(length(ride), 76, delta=5)
        self.assertIn("full mission", json.loads(ride.with_suffix(".json").read_text())["title"])
        free = sorted((D["ready"] / "freeroam").glob("*.mp4"))
        self.assertEqual(len(free), 1)
        self.assertAlmostEqual(length(free[0]), 63, delta=5)  # 90-150 s, joined over the part boundary
        self.assertTrue((D["shelf"] / "story" / "bank-job" / "mission.json").exists())  # waits
        self.assertFalse((D["raw"] / f"{s1}.mp4").exists())  # raw deleted once shelved
        self.assertEqual(len(list(D["pool"].glob("*.mp4"))), 3)  # score >= 6, not spoiler

        # Broadcast 2: "Bank Job" goes on and is passed; its video joins both.
        broadcast("20261211-200000", 70)
        self.assertEqual(main(), 0)
        s2 = "20261211-200000"
        (D["moments"] / s2 / "part-00.json").write_text(json.dumps({
            "segments": [seg("00:00", "01:10", "story", "Bank Job", "passed")], "moments": []}))
        self.assertEqual(main(), 0)
        bank = D["ready"] / "story" / f"bank-job-{s1}.mp4"
        self.assertTrue(bank.exists())
        self.assertAlmostEqual(length(bank), 20 + 70 + 4, delta=6)
        self.assertFalse((D["shelf"] / "story" / "bank-job").exists())


if __name__ == "__main__":
    unittest.main()
