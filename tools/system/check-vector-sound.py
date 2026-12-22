#!/usr/bin/env python3
"""Does RetroArch's vector sound code (vector_sound=1 in apps.sh) give the same samples?

Lab only. Builds the frontend's own conversion, resampler and clipping twice for AArch64,
as apps.sh does with and without the define, plays the same loud and quiet input through
both and compares what would reach the sound card. Not for a core above 48 kHz (mGBA makes
65,536): there the vector code rounds the filter up to 16 taps instead of 12, so the
samples are those of a slightly longer filter and can't be compared one by one.

    check-vector-sound.py RETROARCH-SOURCE --cc aarch64-linux-gnu-gcc --run qemu-aarch64
"""
import argparse
import array
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

PROGRAM = r"""
#include <math.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <audio/audio_resampler.h>
#include <audio/conversion/s16_to_float.h>
#include <features/features_cpu.h>
#ifdef __ARM_NEON__
#include <arm_neon.h>
static bool clamp_float_neon_enabled = true;
#endif
struct state { float *output_samples_buf; };
static void clip(struct state *audio_st, unsigned output_frames)
{
@CLIP@
extern retro_resampler_t sinc_resampler;
static const struct resampler_config config;
int main(int argc, char **argv)
{
    static int16_t in[8192];
    static float loose[8192], out[65536];
    double rate = atof(argv[1]);
    float gain = atof(argv[2]);
    struct state state = {out};
    unsigned random = 1, at = 0;
    void *resampler = sinc_resampler.init(&config, 48000 / rate, RESAMPLER_QUALITY_LOWER, cpu_features_get());
    if (argc != 3 || !resampler) return 1;
    convert_s16_to_float_init_simd();
    for (unsigned frame = 0; frame < 3000; frame++) {
        unsigned n = rate / 60 + (frame & 1);       /* odd lengths reach the scalar tails */
        struct resampler_data d = {.data_in = loose, .data_out = out, .input_frames = n};
        for (unsigned i = 0; i < 2 * n; i++, at++) switch (frame / 500) {
            case 0: in[i] = lrint(32767 * sin((at / 2) * (440 + 7 * (at & 1)) * 6.283185307 / rate)); break;
            case 1: in[i] = at / 100 & 1 ? 32767 : -32768; break;                   /* full scale edges ring and clip */
            case 2: random = random * 1103515245 + 12345; in[i] = random >> 16; break;
            case 3: in[i] = lrint(300 * sin(at * at * 1e-9)); break;                /* a quiet sweep */
            case 4: in[i] = at % 5000 < 2 ? 32767 : 0; break;
            default: in[i] = 0;
        }
        convert_s16_to_float(loose, in, 2 * n, gain);
        d.ratio = 48000 / rate * (1 + 0.005 * sin(frame * 0.05));                   /* as rate control moves it */
        sinc_resampler.process(resampler, &d);
        clip(&state, d.output_frames);
        fwrite(out, 8, d.output_frames, stdout);
    }
    return 0;
}
"""


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("source", type=Path)
    p.add_argument("--cc", default="aarch64-linux-gnu-gcc")
    p.add_argument("--run", default="")
    a = p.parse_args()
    driver = (a.source / "audio/audio_driver.c").read_text()
    start = driver.index("         unsigned i              = 0;\n         unsigned total_samples  = output_frames * 2;")
    clip = driver[start:driver.index("      /* If the audio driver supports float samples,", start)]
    common = a.source / "libretro-common"
    failed = False
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        (folder / "check.c").write_text(PROGRAM.replace("@CLIP@", clip + "\n"))
        for name, define in (("plain", []), ("vector", ["-D__ARM_NEON__"])):
            subprocess.run([*shlex.split(a.cc), "-std=gnu11", "-O2", "-mcpu=cortex-a53", "-w", *define, f"-I{common}/include", folder / "check.c",
                            common / "audio/conversion/s16_to_float.c", common / "audio/resampler/drivers/sinc_resampler.c",
                            common / "features/features_cpu.c", common / "memmap/memalign.c", common / "compat/compat_strl.c",
                            common / "streams/file_stream.c", common / "vfs/vfs_implementation.c", common / "file/file_path.c",
                            common / "file/file_path_io.c", common / "string/stdstring.c", common / "encodings/encoding_utf.c",
                            common / "time/rtime.c", common / "lists/string_list.c", common / "compat/fopen_utf8.c",
                            "-static", "-lm", "-lpthread", "-o", folder / name], check=True)
        for rate in (32040, 32768, 44100, 48000):
            for gain in (1.0, 2.0):
                one, two = (array.array("f", subprocess.run([*shlex.split(a.run), folder / n, str(rate), str(gain)],
                                                            check=True, capture_output=True).stdout) for n in ("plain", "vector"))
                assert len(one) == len(two) > 4_000_000, (len(one), len(two))
                most, steps, clips = 0.0, 0, 0
                for x, y in zip(one, two):
                    if x != y:
                        most = max(most, abs(x - y))
                        steps = max(steps, abs(round(x * 32767) - round(y * 32767)))
                        clips += (abs(x) >= 1) != (abs(y) >= 1) and abs(round(x * 32767) - round(y * 32767)) > 0
                loud = sum(abs(x) >= 1 for x in one)
                print(f"{rate} Hz, gain {gain:g}: {len(one):,} samples, {loud:,} clipped, largest difference {most * 32767:.4f} of a 16-bit step"
                      f" ({most * 8388607:.1f} of a 24-bit one), {clips} clip on one side only")
                failed |= steps > 1 or clips > 0 or most * 32767 > 0.05
    sys.exit(failed)


if __name__ == "__main__":
    main()
