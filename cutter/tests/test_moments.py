import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("ROOT", tempfile.mkdtemp())

from cutter import config, moments  # noqa: E402


class Timestamps(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(moments.ts("01:30"), 90)
        self.assertEqual(moments.ts("1:00:05"), 3605)
        self.assertEqual(moments.ts(12), 12)


class LoadMoments(unittest.TestCase):
    def setUp(self):
        self.s = self.id().rsplit(".", 1)[-1]
        (config.D["proxy"] / self.s).mkdir(parents=True, exist_ok=True)
        (config.D["moments"] / self.s).mkdir(parents=True, exist_ok=True)
        (config.D["proxy"] / self.s / "parts.json").write_text(json.dumps(
            {"session": self.s, "parts": [{"part": "part-00.mp4", "offset": 0},
                                          {"part": "part-01.mp4", "offset": 3300}]}))

    def write(self, part, data):
        (config.D["moments"] / self.s / f"{part}.json").write_text(json.dumps(data))

    def test_waits_for_every_part(self):
        self.write("part-00", {"moments": []})
        self.assertIsNone(moments.load_moments(self.s))

    def test_offsets_padding_and_filtering(self):
        self.write("part-00", {"category": "story", "moments": [
            {"start": "00:10", "end": "00:30", "score": 8},
            {"start": "00:40", "end": "00:41", "score": 9},      # under 3 s: dropped
            {"start": "bad", "end": "00:50", "score": 9}]})      # unparsable: dropped
        self.write("part-01", {"moments": [{"start": "00:00", "end": "00:20", "score": "7", "mode": "story"}]})
        out = moments.load_moments(self.s)
        self.assertEqual(len(out), 2)
        self.assertEqual((out[0]["start"], out[0]["end"], out[0]["mode"]), (8.5, 31.5, "story"))
        self.assertEqual((out[1]["start"], out[1]["end"]), (3298.5, 3321.5))
        self.assertEqual((out[1]["mode"], out[1]["score"]), ("story", 7))  # score made an int


if __name__ == "__main__":
    unittest.main()
