"""Settings from the environment, and the directory layout under ROOT."""
import os
from pathlib import Path

ROOT = Path(os.environ.get("ROOT", "/recordings"))
PART_MINUTES = int(os.environ.get("PART_MINUTES", "55"))  # Gemini app: 1 h per prompt
IDLE_SECONDS = int(os.environ.get("IDLE_SECONDS", "300"))  # flv untouched this long = done
POOL_MIN_SCORE = int(os.environ.get("POOL_MIN_SCORE", "6"))
SHORT_MIN_SCORE = int(os.environ.get("SHORT_MIN_SCORE", "7"))
SHORT_LEAD = float(os.environ.get("SHORT_LEAD", "6"))  # seconds of build-up before a short's peak
LONGFORM_MINUTES = int(os.environ.get("LONGFORM_MINUTES", "15"))
# Full videos. Story footage waits on the shelf until its mission is passed, at
# most STORY_HOLD_DAYS; free roam waits until there is enough for one video.
STORY_HOLD_DAYS = float(os.environ.get("STORY_HOLD_DAYS", "14"))
FREEROAM_MIN_MINUTES = float(os.environ.get("FREEROAM_MIN_MINUTES", "10"))
FREEROAM_HOLD_DAYS = float(os.environ.get("FREEROAM_HOLD_DAYS", "7"))
FREEROAM_PART_MINUTES = float(os.environ.get("FREEROAM_PART_MINUTES", "60"))
GAME = os.environ.get("GAME", "GTA 6")
PAD = 1.5  # seconds of lead-in/out around each moment

D = {k: ROOT / k for k in ("incoming", "raw", "proxy", "moments", "ready", "pool", "shelf",
                            "state", "work")}
