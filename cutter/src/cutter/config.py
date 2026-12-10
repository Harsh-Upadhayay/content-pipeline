"""Settings from the environment, and the directory layout under ROOT."""
import os
from pathlib import Path

ROOT = Path(os.environ.get("ROOT", "/recordings"))
PART_MINUTES = int(os.environ.get("PART_MINUTES", "55"))  # Gemini app: 1 h per prompt
IDLE_SECONDS = int(os.environ.get("IDLE_SECONDS", "300"))  # flv untouched this long = done
POOL_MIN_SCORE = int(os.environ.get("POOL_MIN_SCORE", "6"))
SHORT_MIN_SCORE = int(os.environ.get("SHORT_MIN_SCORE", "7"))
FREEROAM_MIN_SCORE = int(os.environ.get("FREEROAM_MIN_SCORE", "6"))
STORY_MIN_SCORE = int(os.environ.get("STORY_MIN_SCORE", "3"))
LONGFORM_MINUTES = int(os.environ.get("LONGFORM_MINUTES", "15"))
GAME = os.environ.get("GAME", "GTA 6")
PAD = 1.5  # seconds of lead-in/out around each moment

D = {k: ROOT / k for k in ("incoming", "raw", "proxy", "moments", "ready", "pool", "state", "work")}
