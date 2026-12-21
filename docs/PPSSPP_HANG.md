# PPSSPP early-game hang

**Analysis / host configuration; needs B.** The board reports WipEout
Pure hung twice and Burnout Legends once on B, with a hot PPSSPP thread
and idle GPU. WipEout Pulse ran. No game, firmware, device, or
PPSSPP executable was run for this audit. The single busy thread does
not identify the subsystem.

## FFmpeg versions and configuration

[The provider recipe](../tools/system/providers.sh#L78-L99) builds the pinned
PPSSPPSDL with `USE_SYSTEM_FFMPEG=ON`. The
[PPSSPP input lock](../tools/system/providers.sources) is `afbc66a318b8`
(v1.20.2). Its
[CMake FFmpeg path](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/CMakeLists.txt#L982-L1057)
resolves avcodec, avformat, avutil, swresample and swscale from the
target SDK on this route; otherwise it looks in a per-platform
bundled directory. The [bundled AArch64 gitlink](https://github.com/hrydgard/ppsspp-ffmpeg/tree/1e3b4965632f60b1d85360261d1b9dd45444bc71/linux/aarch64/include)
reports source build `a5baf97` and avcodec **57.24.102**, avformat
**57.25.100**, avutil **55.17.103**. It is not the same library with a
different link mode.

**Host:** verified the PPSSPP archive, Buildroot 2025.02.20 archive, and
FFmpeg 6.1.5 archive against their locked hashes. Buildroot's
`package/ffmpeg/ffmpeg.mk:7` selects **6.1.5** (avcodec **60**,
avformat **60**, avutil **58**). Resolved the checked-in
[RG34XX-SP defconfig](../tools/system/rg34xx_sp_defconfig) using GCC
14.2 for Kconfig. Replayed the exact provider patches on the pinned
source; all four audited media translation units stayed byte-identical
(`MediaEngine`, `SimpleAudioDec`, `sceMpeg`, `scePsmf`).


```sh
make -C "$BR" O="$OUT" BR2_DEFCONFIG="$REPO/tools/system/rg34xx_sp_defconfig" defconfig
make -s -C "$OUT" printvars VARS=FFMPEG_CONF_OPTS
```

Decoders, demuxers and parsers each resolve to `"all"`; emitted FFmpeg
flags enable avcodec, avformat and swscale and do not narrow their
registries. The CLI tools are disabled, not the libraries. The exact
6.1.5 source `configure --list-*` lists H.264, ATRAC3, ATRAC3+, AAC and
MP3 decoders, MPEG program-stream (`mpegps`) demuxing and H.264/MPEG-video
parsers. A PSP movie is not a decoder named `pmf`: PPSSPP supplies
[custom AVIO and probes stream input](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HW/MediaEngine.cpp#L273-L309).
ATRAC3/3+ normally use PPSSPP's own decoders; the FFmpeg audio override
and other formats use a different route
([factory and codec IDs](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HW/SimpleAudioDec.cpp#L143-L185)).

These results rule out an explicit Buildroot codec allowlist that drops
the movie path. They do not substitute for the canonical SDK's
`config_components.h` or actual decoder lookup on B.

## Candidates, in order

| Candidate | Disposition | Source evidence |
| --- | --- | --- |
| PSMF video catch-up spins after no progress | **Supported candidate; needs B** | [`scePsmf.cpp:1556–1595`](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HLE/scePsmf.cpp#L1556-L1595) retries while behind audio and not at video end. It ignores the return from `stepVideo`, so an unchanged timestamp without end can repeat without reaching the ring refill below. No evidence either title reaches this loop. |
| System FFmpeg changes demux/decode progress | **Supported difference; needs B** | [`MediaEngine.cpp:676–765`](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HW/MediaEngine.cpp#L676-L765) selects send/receive above avcodec 57.48.101 and ignores send status. Bundled 57.24.102 instead takes legacy decode. Non-end packets can be consumed without a frame; a nonpositive result **at** end breaks. Thus an EOF alone is not proof of an infinite inner loop. The format context also takes the newer `codecpar` branch on 6.1.5 ([lines 317–329](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HW/MediaEngine.cpp#L317-L329)). |
| Fast-seek and alternate PMP queue loops run forever on a no-frame result alone | **Ruled out as unbounded outer loops** | The seek wrapper counts 50 tries and its inner timestamp loops share a 1,000-step limit ([seek wrapper](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HLE/scePsmf.cpp#L1311-L1329), [inner seek](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HW/MediaEngine.cpp#L487-L516)); this does not bound a single call that never returns. The PMP queue pops each iteration ([`sceMpeg.cpp:1098–1120`](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HLE/sceMpeg.cpp#L1098-L1120)). |
| Timing or another non-decoder subsystem | **Needs B** | Upstream [#22838](https://github.com/hrydgard/ppsspp/pull/22838) changed lag-sync pacing; that is an alternative when the hot stack is timing/JIT, not a movie diagnosis. |

An [older upstream system-FFmpeg freeze](https://github.com/hrydgard/ppsspp/issues/17493)
concerns Final Fantasy IV, not either birdOS title. Post-pin
[#22785](https://github.com/hrydgard/ppsspp/pull/22785) replaces the
legacy prebuilt bundle with a trimmed in-tree source build. The
[2.0 release](https://www.ppsspp.org/news/release-2.0/) changes movie
emulation more broadly using a new sceVideocodec path. Neither source
confirms a fix for these two B observations. Do not substitute 2.0 in
the first A/B: it changes too many independent variables.

## One discriminating B trial

The device owner should alternate two v1.20.2 builds from the same
birdOS recipe: the current 6.1.5 backend and the pinned bundled backend.
Keep patched source, saves, settings, renderer and launch route
matched. At the same reproducible hang (and at the same scene of the
working control), sample the hot stack and record packet progress,
last video/audio PTS, receive status and end-of-video state. A stall
only with 6.1.5 in the movie-progress loop supports the FFmpeg
hypothesis. An unchanged non-video hot stack or the same stall on
both backends sends the investigation elsewhere. Keep this diagnostic
out of build defaults and off the normal play path.

**Still open:** a matched headless comparison with original synthetic
PSMF content, and the B trace. A stock FFmpeg CLI decode or synthetic
MPEG-PS container without the PSP HLE path cannot close the task.
