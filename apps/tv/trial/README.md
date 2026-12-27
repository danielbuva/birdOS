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
5. Open Watch > TV. The tour takes fourteen times that long.

| Channel | What |
| --- | --- |
| 1 | HLS offered in 360p, 720p and 1080p; the app should pick 720p |
| 2, 3 | HLS, one size: 720p, 1080p |
| 4 | endless MPEG-TS, 720p30 H.264 |
| 5 | endless MPEG-TS, 576p25 MPEG-2 |
| 6 | endless MPEG-TS, 720p50 H.264 |
| 7 | HLS 720p over HTTPS, under a certificate nobody should trust (there when the computer has openssl) |

The lines of `times.txt` follow that order twice: lines 1 to 7 are first visits, 8 to 14 second
visits. `player_cpu_ms` over `held_ms` is the cores busy. `picture_ms=-1` means the channel never
showed.

## A bad network

While a channel plays, ask the server for it, from any computer on the network:

    curl 'http://COMPUTER:8931/slow?kbit=1500&s=30'   # too slow for 720p, 30 s
    curl 'http://COMPUTER:8931/silent?s=20'           # nothing arrives for 20 s
    curl 'http://COMPUTER:8931/normal'                # back at once

The server prints the time of each. `stalls` and `stalled_ms` in the channel's line say what the
player made of it. This stands in for a weak network; it does not try Wi-Fi itself dropping.
