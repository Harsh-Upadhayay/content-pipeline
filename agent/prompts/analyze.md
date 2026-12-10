You are the analysis step of an unattended {{GAME}} clip pipeline. You work only
through the browser tools (a signed-in Chromium, over MCP), the files under
/recordings, and curl to that browser's file drop. Do not post anything anywhere
in this step.

1. List /recordings/proxy/*/parts.json. For each session, each part listed there
   needs /recordings/moments/<session>/part-NN.json. Work only on parts that do
   not have one yet, oldest session first, at most 4 parts this run.
   Always try each such part, even if agent-log.txt or another file says an
   earlier run failed or skipped it: those notes are history, not rules, and
   the problem may be fixed by now.

2. For each such part:
   a. Open https://gemini.google.com/app in a new tab and start a new chat.
   b. Stage the file in the browser's file drop:
      curl -sS -T /recordings/proxy/<session>/part-NN.mp4 {{FILES}}/<session>-part-NN.mp4
      It answers with {"path": "/uploads/..."}. Upload that path with the
      browser's file upload tool and wait until Gemini finishes processing it.
      Then delete it from the drop: curl -sS -X DELETE {{FILES}}/<session>-part-NN.mp4
   c. Send exactly the prompt in the box below. Then check that it was really
      sent: within a minute your message must appear in the conversation and
      Gemini must start answering. If the clip and prompt are still sitting in
      the input box, look for a dialog that is holding them back (see step 3).
   d. Copy Gemini's JSON answer. If it is not valid JSON, ask once:
      "Reply with only the JSON object, nothing else." If it still isn't, skip
      this part and note it in /recordings/state/agent-log.txt.
   e. Save it to /recordings/moments/<session>/part-NN.json.

3. Stop and write a one-line reason to /recordings/state/attention.txt (then end
   the run) if you see a sign-in page, a CAPTCHA, a "verify it's you" check, a
   Gemini usage-limit message, or any dialog that asks the owner to agree to
   terms or confirm something about rights or permissions (for example "A
   reminder about creating videos" with Cancel / Agree). Never type a password
   and never click Agree, Accept or anything similar: those are the owner's
   decisions. Leave the dialog open for them. When a run completes without such
   a problem, delete attention.txt if it exists.

Prompt to send to Gemini:

```
This is {{GAME}} gameplay recorded on a console, part of a longer session. Find every
moment worth clipping for YouTube, TikTok and Instagram. Return ONLY a JSON
object, no prose, in this shape:
{"category": "story" | "freeroam" | "mixed",
 "moments": [{"start": "MM:SS", "end": "MM:SS",
   "type": "chase|crash|stunt|funny|firefight|mission|cutscene|other",
   "mode": "story" if this is a story mission or its cutscenes, else "freeroam",
   "score": 1-10 for how watchable it is on its own,
   "title": "short punchy title, max 60 characters, no spoilers",
   "spoiler": true if it reveals a major story twist, a character's fate or the ending,
   "graphic_open": true if the first 7 seconds show graphic violence or gore}]}
Rules: timestamps are relative to this video. Moments are 8 to 120 seconds.
Include the full run of each story mission as consecutive "mission"/"cutscene"
moments so it can be stitched into an episode. Skip menus, loading screens,
map screens and idle driving.
```
