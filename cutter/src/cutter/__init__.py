"""Gameplay clip cutter (the game is the GAME setting; GTA 6 today). Runs as a CronJob every 10 minutes (`python3 -m cutter`); every step is idempotent,
so a run that dies halfway is simply finished by the next one.

Directory contract under /recordings (shared with the recorder and the agent):

  incoming/<name>.flv          nginx-rtmp writes the live broadcast here
  raw/<session>.mp4            finished session, remuxed (no re-encode)
  proxy/<session>/part-NN.mp4  720p30 parts of <= PART_MINUTES for the Gemini website
  proxy/<session>/parts.json   start offset (seconds) of each part
  moments/<session>/part-NN.json   written by the agent from Gemini's answer
  ready/<kind>/<id>.mp4 + .json    finished videos + title/description for posting
                               (the agent deletes each once it is on every platform)
  pool/<session>-NN.mp4 + .json  that session's best moments, kept only until the
                               weekly best-of is built, so raw sessions can go
  shelf/story/<mission>/       lossless story footage until the mission is passed
  shelf/freeroam/              lossless free roam until there is a video's worth
  state/cut-<session>.done     marker: this session's moments have been cut
  state/week-<YYYY-Www>.done   marker: that week's long-form best-of is built

Part JSON (the agent asks Gemini for exactly this):
  {"segments": [{"start": "MM:SS", "end": "...", "kind": "story" | "freeroam" | "dead",
                 "mission": "...", "outcome": "passed" | "failed" | ""}],
   "moments": [{"start": "MM:SS" or "H:MM:SS", "end": "...", "peak": "...",
                "type": "chase|crash|stunt|funny|firefight|mission|cutscene|other",
                "mode": "story" | "freeroam",
                "score": 1-10, "title": "...",
                "spoiler": false, "graphic_open": false}]}

Storage rule: nothing is kept longer than it is needed. A raw session is deleted
as soon as it has been cut, proxies with it, and the weekly pool once used.

Policy rules baked in (see README): spoiler moments never become shorts or titles;
moments flagged graphic_open never open a video (YouTube pays no ads on graphic
violence in the first 7 seconds); a short is never a cutscene on its own (Rockstar
removes isolated cinematics). Full mission videos keep everything.
"""
