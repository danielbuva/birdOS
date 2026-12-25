# A TV timing trial

Test channels served from a computer on the handheld's network, and the app's own
[timing](../README.md#measuring-on-a-handheld). Nothing has to be downloaded or passed around.

1. Make the media once: `sh apps/tv/trial/make-media.sh ~/tv-media` (ffmpeg with libx264).
2. Serve it: `python3 apps/tv/trial/serve.py ~/tv-media`
3. Build and sign the app's package: `tools/apps/release.sh KEY OUT tv` (Docker; the apps'
   toolbox image). `KEY` is the apps key the handheld's build trusts.
4. Add `OUT/tv-1.birdapp` to the handheld (`bird-store add FILE`), write
   `http://COMPUTER:8931/list.m3u` into a `.txt` file in `MEDIA/WATCH/TV`, and put the seconds
   per channel into `Bird/app-files/tv/measure`.
5. Open Watch > TV. The tour takes twelve times that long.

| Channel | What |
| --- | --- |
| 1 | HLS offered in 360p, 720p and 1080p; the app should pick 720p |
| 2, 3 | HLS, one size: 720p, 1080p |
| 4 | endless MPEG-TS, 720p30 H.264 |
| 5 | endless MPEG-TS, 576p25 MPEG-2 |
| 6 | endless MPEG-TS, 720p50 H.264 |

The lines of `times.txt` follow that order twice: lines 1 to 6 are first visits, 7 to 12 second
visits. `player_cpu_ms` over `held_ms` is the cores busy. `picture_ms=-1` means the channel never
showed.
