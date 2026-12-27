#!/usr/bin/env python3
"""tools/a53/codec-rate.c against a pretend codec, and its reader codec_rate.py.

The pretend codec runs at the speed the two clock words say, so the program must
have worked them out right. Whatever ends it, the words must be as before.
"""
from pathlib import Path
import array
import json
import math
import os
import shutil
import signal
import struct
import subprocess
from host_wait import process_communicate, process_wait
import sys
import tempfile
import time
import wave

ROOT = Path(__file__).resolve().parents[3]
cc = os.environ.get("CC") or shutil.which("cc")
if not sys.platform.startswith("linux") or not cc:
    print("SKIP: needs Linux and a C compiler")
    raise SystemExit(77)
if subprocess.run([cc, "-E", "-"], input=b"#include <sound/asound.h>\n", capture_output=True).returncode:
    print("SKIP: needs the kernel's sound headers")
    raise SystemExit(77)

FAKE = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <sound/asound.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

static uint32_t *words;
static int16_t ring[4096 * 2];
static double at, last, carrier;
static unsigned long appl, done;
static int running;
static FILE *heard;

int fake_open(const char *path, int flags, ...)
{
    if (strcmp(path, "/dev/snd/pcmC0D0p")) return openat(AT_FDCWD, path, flags);
    if (getenv("TAKEN")) { errno = EBUSY; return -1; }
    return dup(2);
}
void *fake_mmap(void *a, size_t size, int prot, int flags, int fd, off_t offset)
{
    if (size == sizeof(ring)) return ring;
    void *p = mmap(a, size, prot, flags, fd, offset);
    if (!(flags & MAP_ANONYMOUS)) words = p;
    return p;
}
int fake_munmap(void *a, size_t size) { return a == ring ? 0 : munmap(a, size); }
static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}
static void advance(void)
{
    uint32_t pll = words[0x78 / 4], part = words[0x178 / 4];
    double t = now(), n = (pll >> 8 & 255) + 1 + (part & 0x1ffff) / 131072.0, m = (pll >> 16 & 63) + 1;
    double kernel = carrier == 44100 ? 90316800 : 98304000;
    if (running) at += (t - last) * carrier * (24e6 * n / m / 2) / kernel;
    last = t;
    for (; running && done < (unsigned long)at; done++) fwrite(ring + done % 4096 * 2, 2, 1, heard);
}
int fake_ioctl(int fd, unsigned long request, ...)
{
    va_list args;
    va_start(args, request);
    void *p = va_arg(args, void *);
    va_end(args);
    if (request == SNDRV_PCM_IOCTL_USER_PVERSION) return 0;
    if (request == SNDRV_PCM_IOCTL_HW_PARAMS) {
        struct snd_pcm_hw_params *h = p;
        unsigned rate = h->intervals[SNDRV_PCM_HW_PARAM_RATE - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL].min;
        if (rate != 32000 && rate != 44100 && rate != 48000 && rate != 96000) return errno = EINVAL, -1;
        carrier = rate;
        words[0x78 / 4] = 0x90000000 | 1 << 24 | (rate == 44100 ? 21 << 8 | 2 << 16 : 39 << 8 | 4 << 16);
        words[0x178 / 4] = rate == 44100 ? 0xc001288d : 0xc001eb85;
        if (getenv("ODD")) words[0x178 / 4] ^= 1;
        at = done = appl = running = 0;
        return 0;
    }
    if (request == SNDRV_PCM_IOCTL_SW_PARAMS || request == SNDRV_PCM_IOCTL_PREPARE) return 0;
    if (request == SNDRV_PCM_IOCTL_START) {
        char name[200];
        static int number;
        snprintf(name, sizeof(name), "%s.%d", getenv("HEARD"), number++);
        heard = fopen(name, "w");
        last = now();
        return running = 1, 0;
    }
    if (request == SNDRV_PCM_IOCTL_DROP) { fclose(heard); return running = 0; }
    if (request == SNDRV_PCM_IOCTL_SYNC_PTR) {
        struct snd_pcm_sync_ptr *s = p;
        if (getenv("CRASH") && at > 8000) abort();
        if (getenv("HANG") && at > 8000) for (;;) pause();
        advance();
        if (s->flags & SNDRV_PCM_SYNC_PTR_APPL) s->c.control.appl_ptr = appl; else appl = s->c.control.appl_ptr;
        s->s.status.hw_ptr = done;
        s->s.status.state = running ? SNDRV_PCM_STATE_RUNNING : SNDRV_PCM_STATE_PREPARED;
        s->s.status.tstamp.tv_sec = (long)last;
        s->s.status.tstamp.tv_nsec = (last - (long)last) * 1e9;
        return 0;
    }
    return errno = EINVAL, -1;
}
"""

work = Path(tempfile.mkdtemp())
try:
    (work/"fake.c").write_text(FAKE)
    subprocess.run([cc, "-c", "-O1", "-w", work/"fake.c", "-o", work/"fake.o"], check=True)
    subprocess.run([cc, "-c", "-O1", "-U_FORTIFY_SOURCE", "-Wall", "-Wextra", "-Werror", "-Dopen=fake_open",
                    "-Dioctl=fake_ioctl", "-Dmmap=fake_mmap", "-Dmunmap=fake_munmap",
                    ROOT/"tools/a53/codec-rate.c", "-o", work/"rate.o"], check=True)
    subprocess.run([cc, work/"fake.o", work/"rate.o", "-o", work/"rate", "-lm"], check=True)

    def start(name, *args, **env):
        (work/f"{name}.mem").write_bytes(bytes(4096))
        return subprocess.Popen([work/"rate", "--memory", work/f"{name}.mem", *map(str, args)], text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env={"HEARD": str(work/str(name)), **env})

    def words(name):
        data = (work/f"{name}.mem").read_bytes()
        return struct.unpack_from("<I", data, 0x78)[0], struct.unpack_from("<I", data, 0x178)[0]

    FAMILY = {48: (0x91042700, 0xc001eb85), 44: (0x91021500, 0xc001288d)}

    def reader(path, *more):
        p = subprocess.run([sys.executable, ROOT/"tools/a53/codec_rate.py", path, *more], text=True, capture_output=True)
        return p.returncode, p.stdout + p.stderr

    def save(path, samples, rate):
        with wave.open(str(path), "wb") as f:
            f.setnchannels(1); f.setsampwidth(2); f.setframerate(rate)
            f.writeframes(array.array("h", samples).tobytes())

    # All five rates side by side. A slow test host may wake late, so the spare is large here.
    runs = {r: start(r, "--rate", r, "--seconds", 4, "--spare", 20) for r in (32040, 32768, 44100, 48000, 65536)}
    ends = {"crash": start("crash", "--rate", 32040, "--seconds", 2, CRASH="1"),
            "signal": start("signal", "--rate", 32768, "--seconds", 6)}
    time.sleep(1.5)
    moved = words("signal")
    ends["signal"].send_signal(signal.SIGTERM)
    assert moved != FAMILY[48], "the clock had not moved yet"
    for name, word in (("crash", "failed"), ("signal", "signal")):
        out, err = ends[name].communicate(timeout=60)
        assert ends[name].returncode == 1 and word in out and '"restored":true' in out, (name, out, err)
        assert words(name) == FAMILY[48], (name, words(name))
    for rate, p in runs.items():
        out, err = p.communicate(timeout=120)
        assert p.returncode == 0, (rate, out, err)
        result = json.loads(out)
        (work/"one.json").write_text(out)
        assert result["restored"] and words(rate) == FAMILY[44 if rate == 44100 else 48]
        assert [x["test"] for x in result["plays"]] == ["steady", "nudge", "jump"]
        for i, x in enumerate(result["plays"]):
            assert abs(x["set_hz"] / rate - 1) < 0.5e-6, x
            assert 22 <= x["n"] <= 40, x
            assert (x["moves"] == 0) == (x["test"] == "steady") and x["moves"] != 1, x
            if x["test"] == "steady":
                assert abs(x["measured_hz"] / rate - 1) < 50e-6, x
            if x["gaps"]:
                print(f"note: this host woke {x['woke_late_ms']} ms late")
                continue
            # What left the ring is one unbroken tone.
            heard = array.array("h", (work/f"{rate}.{i}").read_bytes())
            save(work/"one.wav", heard, rate)
            code, text = reader(work/"one.wav")
            assert code == 0 and "440.0" in text, text

    # Nothing changes when the codec is taken or the clock is not the kernel's.
    p = start("taken", TAKEN="1")
    assert "Wait five" in process_communicate(p, "codec rejected request output", 120)[1] and p.returncode == 1 and words("taken") == (0, 0)
    p = start("odd", ODD="1")
    assert "Nothing was changed" in process_communicate(p, "codec rejected request output", 120)[1] and p.returncode == 1
    assert words("odd") == (FAMILY[48][0], FAMILY[48][1] ^ 1)
    assert process_wait(start("bad", "--rate", 22050), "invalid codec rate exit", 120) == 2

    # The reader finds what it should, in a recording with a little noise.
    def tone(cut=0, add=0, hold=0, pitch=440.0):
        out, phase = [0] * 24000, 0.0
        for i in range(96000):
            if i == 48000:
                phase += cut
            v = 3000 * math.sin(phase) * min(1, i / 480, (96000 - i) / 480) + (i * 7919 % 13 - 6)
            v = v + add if i == 48000 else v
            out.append(0 if 48000 <= i < 48000 + hold else int(v))
            phase += 2 * math.pi * pitch / 48000
        return out + [0] * 24000
    for what, samples, word in (("clean", tone(), "clean"), ("click", tone(add=300), "click at 1.50"),
                                ("slip", tone(cut=0.2), "slip at 1.50"), ("gap", tone(hold=400), "gaps 1"),
                                ("pitch", tone(pitch=432.0), "432.0")):
        save(work/"made.wav", samples, 48000)
        code, text = reader(work/"made.wav")
        assert code == (what != "clean") and word in text, (what, text)
    save(work/"made.wav", tone() + tone(add=300), 48000)
    (work/"made.json").write_text('{"plays":[{"rate":1,"test":"a"},{"rate":2,"test":"b"}]}')
    code, text = reader(work/"made.wav", work/"made.json")
    assert code == 1 and "1 a" in text and "2 b" in text and text.count("LOOK") == 1, text
    print("PASS codec-rate sets every rate and puts the clock back, and its reader finds clicks, slips and gaps")
finally:
    shutil.rmtree(work)
