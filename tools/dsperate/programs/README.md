# Original DS workload programs

These GPL-2.0-or-later diagnostics contain only locally authored code,
graphics and diagnostic signals. No game, external firmware, proprietary
BIOS, samples, or SDK is required. Each runs autonomously for approximately
30 seconds of emulated DS display time, then holds the result.

| ROM | Workload and visible completion |
| --- | --- |
| cpu.nds | ARM/Thumb compiled calls, stack and 64-word tables; copied position-independent ARM code in ITCM, DTCM table, 16.16 hardware divider versus integer reference; both screens green |
| geometry.nds | 1,600 textured quads/scene, half translucent, changing matrices, packed GXFIFO and 40 DMA transfers; final green clear |
| graphics2d.nds | 4 backgrounds, two affine rotations, 128 sprites, windows and alpha effects; holds final scene |
| capture.nds | 448 full 256×192 captures, sampled readback and DMA redisplay, alternates physical LCD routing; green strip and count of 448. DS capture is engine A only, not a second capture engine for B. |
| blend.nds | Focused 1,800 full-size A+B blends, immutable LCDC source plus changing backdrop, captured C snapshot every 120th frame, alternating physical LCDs. Sampled readback on every frame, final green and count 1,800. |
| audio.nds | 16 PCM/ADPCM/PSG/noise channels, ARM7 timer+FIFO IRQs, 60 ordered verified exchanges; green footer, 60 green reply cells, 16 green seen cells, then silence |

## Rebuild

Use Clang, LLD, llvm-objcopy (tested 19.1.7) and Python 3:
```sh
./build-programs.sh rebuilt
for rom in *.nds; do cmp "$rom" "rebuilt/$rom"; done
```

## Run in DSperate

Build the existing `tools/dsperate/build.sh` stages target (not modified by
these programs). From this directory, set STAGES to that executable (or a
wrapper for your ARM64 guest). FreeBIOS and generated firmware are used
with direct boot. Raw snapshots and PCM are temporary, not release files.

```sh
mkdir -p results
for program in cpu geometry graphics2d capture blend audio; do
  for mode in jit interp; do
    flags=
    [ "$mode" = jit ] || flags=--interp
    audio=
    [ "$program" != audio ] || audio="--dump-audio results/$program.$mode.pcm"
    DS_PROFILE=1 "$STAGES" --direct "$program.nds" $flags --frames 1810 \
      --hash-frames "results/$program.$mode.hash" \
      --sweep-log "results/$program.$mode.sweep" \
      --dump-frames "results/$program.$mode.frame" --dump-at 1809 \
      $audio > "results/$program.$mode.log" 2>&1
  done
done
python3 check-results.py results
# Or check just the capture diagnostics: python3 check-results.py results capture blend
```

Read the per-stage profiles separately; picture equality does not imply
bit-exact sound, real-device throughput or hardware compatibility. The
capture test verifies readback and DMA redisplay (196 samples per image and
destination). The blend test isolates sustained capture, checks four points
every frame and 192 more at each displayed snapshot, verifies real
345,600 capture-line events, and reports the measured stage share. No
platform-specific timing threshold is baked into that checker.
