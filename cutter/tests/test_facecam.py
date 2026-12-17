"""The face-camera loop: records only while live.json names a session, restarts a
recorder that died mid-stream, and flags a tablet that stops answering."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from cutter import facecam


class Loop(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.saved = {k: getattr(facecam, k) for k in ("LIVE", "ATTENTION", "OUT", "recorder", "healthy", "stop")}
        (self.root / "state").mkdir()
        facecam.LIVE, facecam.ATTENTION, facecam.OUT = (self.root / "state/live.json",
                                                         self.root / "state/attention.txt", self.root / "facecam")
        self.started, self.health = [], True
        facecam.recorder = lambda s: self.started.append(s) or subprocess.Popen(["sleep", "60"])
        facecam.stop = lambda p: (p.kill(), p.wait())
        facecam.healthy = lambda: self.health

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(facecam, k, v)
        shutil.rmtree(self.root, ignore_errors=True)

    def test_records_while_live(self):
        loop = facecam.Loop()
        loop.tick(0)
        self.assertEqual(self.started, [])
        facecam.LIVE.write_text(json.dumps({"session": "s1"}))
        loop.tick(5)
        loop.tick(10)
        self.assertEqual(self.started, ["s1"])
        loop.proc.kill()  # recorder dies mid-stream: restarted
        loop.proc.wait()
        loop.tick(15)
        self.assertEqual(self.started, ["s1", "s1"])
        facecam.LIVE.unlink()
        loop.tick(20)
        self.assertIsNone(loop.proc)

    def test_dead_tablet_flagged_once(self):
        loop, self.health = facecam.Loop(), False
        for i in range(5):
            loop.tick(i * facecam.HEALTH_SECONDS)
        self.assertEqual(facecam.ATTENTION.read_text().count("facecam:"), 1)


if __name__ == "__main__":
    unittest.main()
