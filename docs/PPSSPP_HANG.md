# PPSSPP early-game hang

**Fixed and installed.** Wipeout Pure and Burnout Legends stuck in their opening movie in 6 of 7 launches, with one thread
near 100%, an idle GPU and a stop that needed a kill. The movie reader returned 0 when its queue ran dry, and FFmpeg asks
again forever. [The fix](../tools/system/ppsspp.patch) returns `AVERROR_EOF`, and
[check-movie.c](../tools/system/check-movie.c) proves that the movie goes on after a refill. On B, 2026-12-21, 3 of 3
launches of each game then passed the movie and closed in 0.61 to 0.74 s. This page keeps the analysis, made with 1.20.2. 2.0.2 still returns zero there, so
`ppsspp.patch` carries the same line for it and the provider build checks it with `check-movie.c`. The board reports WipEout
Pure hung twice and Burnout Legends once on B, with a hot PPSSPP thread
and idle GPU. WipEout Pulse ran. The source audit used no game, firmware, or device.
The host replay below uses only original synthetic content. The single busy thread does
not identify the subsystem.

**Board diagnosis (B; supersedes the initial catch-up-loop hypothesis):**
[3 of 3 hang stacks](https://github.com/danielbuva/birdOS/issues/5#issuecomment-7929200724)
were inside the MPEG program-stream reader. The pinned
[`MpegReadbuffer`](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HW/MediaEngine.cpp#L222-L236)
returns zero when its input queue is empty. FFmpeg 6.1.5's
[`fill_buffer`](https://github.com/FFmpeg/FFmpeg/blob/n6.1.5/libavformat/aviobuf.c#L545-L609)
only sets EOF on a negative return. For zero, the read position does not
advance and EOF stays clear. The MPEG scanner checks
[`avio_feof`](https://github.com/FFmpeg/FFmpeg/blob/n6.1.5/libavformat/mpeg.c#L171-L186)
and can keep searching when neither changes. The gaming thread owns the
fix: return `AVERROR_EOF` when the read returns no bytes. This lab does
not change the provider or build defaults.

**Refill source check:** when the scanner calls
[`avio_feof`](https://github.com/FFmpeg/FFmpeg/blob/n6.1.5/libavformat/aviobuf.c#L393-L402)
with EOF set, it clears the flag and tries `fill_buffer` again.
A positive callback result then advances the stream without setting EOF.
[`addStreamData`](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HW/MediaEngine.cpp#L461-L485)
also clears PPSSPP's separate video-end flag when more data is added.

**Decoder state source check:** on the newer API,
[`stepVideo`](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HW/MediaEngine.cpp#L676-L705)
unrefs the packet if the demuxer reports EOF and calls
`avcodec_send_packet` only when the packet has a nonzero size.
It never sends a null/drain packet on that path. It can receive a frame
already queued in the decoder or return from the loop without one.
This does not test delayed/reordered frames at actual end-of-file.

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
| PSMF video catch-up spins after no progress | **Not the sampled B hang** | [`scePsmf.cpp:1556–1595`](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HLE/scePsmf.cpp#L1556-L1595) retries while behind audio and not at video end. It ignores the return from `stepVideo`, so an unchanged timestamp without end can repeat without reaching the ring refill below. The B stacks point inside the MPEG reader instead. |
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

## Original headless replay

**Host only, experimental.** The [fixture](../tools/cloud/ppsspp-psmf-smoke/)
uses the upstream PPSSPP Headless runner and the
[pspautotests PSMF ABI](https://github.com/hrydgard/pspautotests/tree/49ed32cd5890d3817d18d253fa7ea95b7faa8279/tests/video/psmfplayer),
not its sample files. The generator encodes 60 original H.264 frames
(160×96, 30000/1001 fps, no B frames), puts each access unit in a
2048-byte program-stream pack with a PTS and adds a PSMF header.
The refill case inserts 768 padding packs (1.5 MiB, larger than
the entire movie ring) between frames 30 and 31. No frame is removed
or corrupted. The ELF checks all 60 frame timestamps without holes,
red pixels in frames 1–30, blue in 31–60, and completion.

Use the same pinned v1.20.2 source, the `psp-*.tgz` dependencies and
patch order from [providers.sh](../tools/system/providers.sh). In two
separate CMake output directories use GCC 14.2 and these common flags:

```sh
cmake -S "$PPSSPP" -B "$out" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  '-DCMAKE_C_FLAGS_RELEASE=-O1 -DNDEBUG' '-DCMAKE_CXX_FLAGS_RELEASE=-O1 -DNDEBUG' \
  -DCMAKE_DISABLE_FIND_PACKAGE_SDL2_ttf=ON -DHEADLESS=ON -DUNITTEST=OFF \
  -DUSING_QT_UI=OFF -DUSE_DISCORD=OFF -DUSE_MINIUPNPC=OFF -DOPENXR=OFF \
  -DVULKAN=OFF -DUSE_WAYLAND_WSI=OFF -DUSING_X11_VULKAN=OFF \
  -DUSE_SYSTEM_FFMPEG="$system" -DFFMPEG_DIR="$ffmpeg_prefix"
cmake --build "$out" --target PPSSPPHeadless
```

For the bundled case use `system=OFF` and the `linux/x86_64`
subtree of the pinned FFmpeg gitlink (verify its Git blob hashes).
For the newer case use `system=ON` and a separate FFmpeg 6.1.5
prefix (source SHA-256
`05fbe9db1f5452a3605bb1d9bf91da9d4bb08162891692e4f172b58c49109412`).
The host FFmpeg build is deliberately small, not the canonical SDK.
Its enabled components cover this video-only replay. The current
system base build's broader component list is checked above:

```sh
"$FFMPEG_SRC/configure" --prefix="$ffmpeg_prefix" --disable-programs \
  --disable-doc --disable-network --disable-autodetect --disable-debug \
  --disable-x86asm --enable-pic --disable-everything --enable-demuxer=mpegps \
  --enable-decoder=h264,atrac3,aac,mp3,pcm_s16le \
  --enable-parser=h264,mpegvideo,mpegaudio,aac
make -j4 && make install
```

The PSP driver was built using [PSPDEV Debian v20261203](https://github.com/pspdev/pspdev/releases/tag/v20261203),
GCC 15.2, archive SHA-256
`63ace3d6269e5ab213dcb787237f4904ffc01a91c5dbedbc83cf616cf4ec892b`.
Host FFmpeg 7.1.6 with libx264 generated the content. Build and run in
scratch, for each resulting headless executable:

```sh
cp "$REPO"/tools/cloud/ppsspp-psmf-smoke/* "$work/"
cd "$work"
python3 make-movie.py original.pmf
python3 make-movie.py --gap original-gap.pmf
make -B psmf-smoke.elf
make -B psmf-smoke-gap.elf TARGET=psmf-smoke-gap SMOKE_EXTRA_CFLAGS=-DTEST_GAP=1
for elf in psmf-smoke.elf psmf-smoke-gap.elf; do
  timeout -k 2 30 "$headless" -r "$PWD" --graphics=software --timeout=15 "$PWD/$elf" >"$elf.log" 2>&1 || exit 1
  grep '^PASS status=200 frames=60 last_pts=177177$' "$elf.log" || exit 1
done
```

| Host build, same patched v1.20.2 source | Plain clip | 1.5 MiB refill gap |
| --- | --- | --- |
| Pinned bundled x86-64 FFmpeg, avcodec 57.24.102 | 60/60, finishes | 60/60, finishes |
| FFmpeg 6.1.5, avcodec 60.31.102, original zero callback | External timeout (exit 124) | External timeout (exit 124) |
| Same 6.1.5 binary recipe, local `AVERROR_EOF` change | 60/60, finishes | 60/60, finishes |

For the last row, only the disposable MediaEngine translation unit was
changed to return `size == 0 ? AVERROR_EOF : size` and log empty/resumed
reads. The padded run recorded **three empty→refill pairs mid-movie**,
first empty at internal video PTS 87087 and first refill of 8192 bytes
at PTS 90090, plus the real EOF at 177177. Both fixed runs finished at
display PTS 177177. The linked MediaEngine object references legacy
`avcodec_decode_video2` in the bundled build and
`avcodec_send_packet` / `avcodec_receive_frame` in the 6.1.5 builds.
This is an x86-64 host result, not a Buildroot or on-device result;
the production fix remains with the gaming thread.

In a separate host AVIO check on this 6.1.5 build, limiting the callback
to the first 30 video packets returned EOF with the flag set. After
making the remaining bytes readable, `avio_feof` cleared the flag and
the MPEG reader returned the other 30 packets. The same check with a
zero return at the empty boundary hit a 3-second wall clock timeout.

**Still needs B:** rerun WipEout Pure and Burnout Legends with the
gaming thread's build and WipEout Pulse as the control. Check real
movies across refill and end-of-file, then confirm gameplay starts.
