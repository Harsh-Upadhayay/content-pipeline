# content-pipeline — gameplay recordings to YouTube, TikTok and Instagram, hands-off

You press **Broadcast** on the console when you start playing. Everything after
that runs on the cluster: the session is recorded, Gemini (through its website,
on your Gemini Pro plan) picks the moments, ffmpeg cuts the videos, and Claude
(Claude Code on your Claude Pro plan) posts them through a real browser. No
platform APIs, no third-party posting tools. The game is a setting (`GAME`,
GTA 6 today), so nothing here is tied to one title.

```
PS5 ──Broadcast (YouTube, public)──▶ YouTube channel
                                         │ yt-dlp: /live polled every 20 s,
                                         │ VOD downloaded once processed
                                         ▼
        content-youtube (watcher) ──▶ /recordings/raw/<session>.mp4
                                                 ▼
        content-cutter (CronJob, every 10 min): raw MP4 → 720p proxies
                                                 ▼
  content-agent 01:00 + 04:00: Claude → browser "social" → gemini.google.com → moments JSON
                                                 ▼
        content-cutter: shorts (9:16) · weekly best-of pool · story and free roam
                        onto the shelf · raw session deleted
                        shelf → one full video per story mission once it is passed
                        (across broadcasts), full free-roam videos (~1 h parts)
                                                 ▼
  content-agent 18:00: Claude → browser "social" → YouTube Studio, TikTok, Instagram
                        → each video deleted once it is on every platform
```

## Moving parts

| Piece | File | What it does |
|---|---|---|
| YouTube watcher | `cutter/src/cutter/youtube.py`, `deploy/youtube.yaml` | Polls the channel's `/live` page with yt-dlp, writes `state/live.json` while a stream is live, then downloads the processed VOD (H.264/AAC, up to 1080p) into `raw/`. No API key. |
| Face camera | `cutter/src/cutter/facecam.py`, `deploy/facecam.yaml` | Records the tablet's RTSP camera stream while `state/live.json` exists, as 5-minute MKV pieces in `facecam/<session>/`. Probes the tablet every 10 min while idle. For the avatar overlay; kept a week for now. |
| Fake Twitch (legacy) | `capture/`, `deploy/capture.yaml`, `deploy/config/dnsmasq.conf` | dnsmasq answers Twitch ingest names with worker-3's IP; nginx-rtmp records each broadcast. hostPorts 53 and 1935 on `k3s-worker-3` only. |
| Cutter | `cutter/`, `deploy/cutter-cronjob.yaml` | Remux, 55-min 720p proxies for Gemini, then cuts from Gemini's timeline and moments. Deletes each raw session once cut and shelved. |
| Agent | `agent/`, `deploy/agent.yaml` | Claude Code on a schedule, driving a browser from the `browsers` app over MCP. |

## Storage: nothing kept longer than needed

- Raw session: until it has been analysed and cut, normally the next night.
- Proxies for Gemini: deleted with the raw session.
- Shelf (`/recordings/shelf`): lossless story footage of a mission not yet passed,
  and free roam until there are 10 minutes of it. A mission still unfinished
  after 14 days goes out as it is, marked unfinished.
- Weekly pool: the best ~12 moments of each session as small clips, deleted once
  that week's best-of is built (Wednesday of the following week).
- Finished videos: deleted after they are posted to every platform; the ledger
  `/recordings/state/posted.json` keeps the record.

Expected peak is about 20 GB; the volume is 50Gi.

## One-time setup

1. **Browser.** Deploy the browsers app first. At `https://browsers.in.neovara.uk`
   create a browser named `social` with "Keep sign-ins" on, open its desktop, and
   sign in to gemini.google.com, studio.youtube.com, tiktok.com and instagram.com.
2. **Check disk.** 50Gi on worker-3's HDD Longhorn, shared with Immich.
3. **Claude token in SSM**, then force ESO to sync:
   ```sh
   claude setup-token   # on your Mac; prints a long-lived Pro-plan token
   aws ssm put-parameter --type SecureString \
     --name /neovara/homeinfra/content-pipeline/claude-oauth-token --value '<token>'
   kubectl annotate externalsecret -n content-pipeline content-agent-claude force-sync=$(date +%s) --overwrite
   ```
4. **PS5:** sign in to Twitch (Settings > Users and Accounts > Linked Services),
   then Settings > Network > Set Up Internet Connection > your Wi-Fi > Advanced
   Settings > DNS Manual: primary **192.168.1.24**, secondary **192.168.1.24**.
   The same address twice on purpose: a public secondary would occasionally send
   a broadcast to the real Twitch, live.
5. **Test:** a 2-minute Broadcast, then
   `kubectl logs -n content-pipeline deploy/content-capture -c rtmp` should show a
   publish and `/recordings/incoming` an `.flv`. If the PS5 says it can't connect,
   the plain-RTMP Twitch endpoint this relies on is gone (see below).

6. **Face camera (tablet).** Put the stream URL in SSM, then sync and restart:
   ```sh
   aws ssm put-parameter --type SecureString \
     --name /neovara/homeinfra/content-pipeline/tabcam-url \
     --value 'rtsps://<user>:<password>@192.168.1.184:8554/live'
   kubectl annotate externalsecret -n content-pipeline content-facecam-tabcam force-sync=$(date +%s) --overwrite
   kubectl rollout restart -n content-pipeline deploy/content-facecam
   ```

## Daily use

Press Broadcast (YouTube) when you start playing, stop it when you're done. Mix
story and free roam freely. Gemini maps every broadcast into story (by mission,
with passed and failed), free roam and dead time (menus, loading, the map):

- **Story:** one full video per mission, cutscenes and all, joined across
  broadcasts in order. Failed attempts are left out; the video is made when the
  mission-passed screen shows up.
- **Free roam:** everything you actually played, minus dead time, in videos of
  up to an hour.
- **Shorts:** the best single moments, from 6 s before the peak.

If posts stop, read `/recordings/state/attention.txt`: the agent writes there when
a site wants a sign-in, a CAPTCHA or a verification, then waits. Fix it in the
`social` browser's desktop; the next run carries on. Run logs are
`/recordings/state/agent-analyze.log` and `agent-post.log`.

## Known risks

- **YouTube capture depends on yt-dlp.** YouTube changes sometimes break yt-dlp
  for a few days; bump `YTDLP_VERSION` in `cutter/Dockerfile`. A VOD that never
  becomes downloadable within 3 days is noted in `attention.txt` and skipped.
  Streams are public, and Content ID can mute or block parts of a stream that
  play licensed music.
- **The old RTMP capture (fake Twitch) is still deployed** because the PS5's DNS
  points at it. Before removing `capture.yaml`, set the PS5's DNS back to
  automatic, or PSN stops resolving.
- **If worker-3 is down, the PS5 has no DNS**, so PSN and online play fail until
  it's back (or the PS5's DNS is set back to automatic).
- **Browser posting can be flagged.** Instagram's and TikTok's terms restrict
  automated access. Defaults stay low: 2 shorts per platform per day.
- **Claude Pro usage.** Browser driving is token-heavy. If runs hit the limit,
  lower the per-run caps in `agent/prompts/post.md` and `agent/prompts/analyze.md`.
- **Content rules** are applied in the cutter: spoiler moments never become
  shorts or titles, a graphic moment never opens a short, and a short is never
  a cutscene on its own (Rockstar removes isolated cinematics). Full mission
  videos keep everything, twists and the ending included, by choice; Rockstar's
  policy allows removing videos that show the ending or a big reveal.
- **Gemini's labels can be wrong.** A misnamed mission ends up as two videos; a
  missed mission-passed screen holds a mission for 14 days.

## Code

```
capture/     image: dnsmasq + nginx-rtmp, and nginx.conf (the recorder)
cutter/      image: ffmpeg + the `cutter` Python package
  src/cutter/  config, media (ffmpeg), ingest (remux, proxies), moments,
               timeline (Gemini's segments), compose (shorts, pool),
               shelf (full story and free-roam videos), longform, __main__
  tests/       unit tests, plus an end-to-end run on a synthetic broadcast
agent/       image: Claude Code + run.sh (the scheduler) + prompts/
deploy/      kustomize manifests Argo CD syncs
```

Run the tests (needs ffmpeg; the end-to-end one takes a couple of minutes):

```sh
cd cutter && PYTHONPATH=src python3 -m unittest discover -s tests
```

## Releasing

1. Merge to `main`. CI runs the tests and pushes images tagged `sha-<short commit>`.
2. Set the three `newTag` values in `deploy/kustomization.yaml` to that tag and merge.
   (Optionally push a `vX.Y.Z` git tag first; CI then also pushes `:X.Y.Z`.)
