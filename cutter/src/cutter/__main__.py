"""Entry point: run every step once. Each is idempotent, so the next CronJob
run finishes whatever this one could not."""
from __future__ import annotations

import shutil
import subprocess
import sys
import time

from .compose import cut_ready_sessions
from .config import D
from .ingest import make_proxies, remux_finished
from .longform import weekly_longform
from .media import log
from .shelf import publish_shelf


def prune() -> None:
    """Pool clips that somehow missed their week, and moment files of sessions long
    cut, are cleared after a month so nothing accumulates silently; face-camera
    recordings after a week."""
    cutoff = time.time() - 30 * 86400
    for p in list(D["pool"].glob("*")) + list(D["moments"].glob("*/*.json")):
        if p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)
    # Face-camera recordings (about 1 GB per hour) are only kept a week until the
    # avatar renderer uses them; nothing reads them yet.
    week = time.time() - 7 * 86400
    for d in (D["state"].parent / "facecam").glob("*"):
        if d.is_dir() and d.stat().st_mtime < week:
            shutil.rmtree(d, ignore_errors=True)


def main() -> int:
    for p in D.values():
        p.mkdir(parents=True, exist_ok=True)
    for step in (remux_finished, make_proxies, cut_ready_sessions, publish_shelf, weekly_longform, prune):
        try:
            step()
        except subprocess.CalledProcessError as e:
            log(f"{step.__name__} failed: {e.stderr.decode('utf-8', 'replace')[-500:] if e.stderr else e}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
