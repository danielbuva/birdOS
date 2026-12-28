#!/usr/bin/env python3
"""The birdOS audio session: names, priorities and saved volume on the host,
and the config, build recipe and codec profile it depends on. Its behaviour
runs in a guest: tools/cloud/audio_guest.py."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[3]
SYSTEM = REPO / "tools/system"
HERE = Path(__file__).resolve().parent

with tempfile.TemporaryDirectory() as tmp:
    probe = Path(tmp) / "probe"
    subprocess.run([os.environ.get("CC", "clang"), "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-g",
                    "-fsanitize=undefined", "-fno-sanitize-recover=all", "-I", SYSTEM, "-o", probe,
                    HERE / "bird-audio-host.c", "-lm"], check=True)
    subprocess.run([probe], cwd=tmp, check=True)

conf = (SYSTEM / "bird-pipewire.conf").read_text()
modules = re.findall(r"name = (libpipewire-module-[a-z-]+)", conf)
# The session starts before the Pulse server, so its first client finds a
# speaker, and after everything that makes nodes, links and metadata.
assert modules[-2:] == ["libpipewire-module-bird-audio", "libpipewire-module-protocol-pulse"], modules
for name in ("rt", "protocol-native", "metadata", "client-node", "client-device", "access", "adapter"):
    assert "libpipewire-module-" + name in modules[:-2], name
assert "module-always-sink" in conf    # clients that come before the card
# Upstream raised these to 256, which doubles a Pulse client's least delay.
for key in ("req", "frag", "quantum"):
    assert re.search(rf"pulse\.min\.{key}\s*=\s*128/48000", conf), key
# The fixes no release has, and the smaller tables, must reach the build and its fingerprint.
compose = (SYSTEM / "compose.sh").read_text()
for name in ("pipewire-alloca.patch", "pipewire-midi.patch", "pipewire-tables.patch", "pipewire-no-bus.patch", "pulse-thread.patch"):
    assert (SYSTEM / name).is_file() and compose.count(name) == 2, name
# Both ends of a Pulse program's sound run at one priority (docs/SCHEDULING.md#sound-under-load).
ends = [re.findall(p, (SYSTEM / name).read_text()) for name, p in (
    ("pulse-thread.patch", r"\.sched_priority = (\d+)"), ("bird-audio.c", r"#define PULSE_PRIORITY (\d+)"))]
assert ends == [["5", "5"], ["5"]], ends
# The Pulse library raises a thread that asked for the highest normal priority, once, and never a
# program's main thread: its game may run there. Here with the patch's own lines.
patch = (SYSTEM / "pulse-thread.patch").read_text()
lines = [x[1:] for x in patch[patch.index("+static void bird_sound_thread"):].split("\n")]
with tempfile.TemporaryDirectory() as name:    # Linux only: gettid
    source, program = Path(name, "raise.c"), Path(name, "raise")
    source.write_text("""#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <stdbool.h>
#include <sys/resource.h>
#include <unistd.h>
static int nice_of_all, raised;
static int raise(const struct sched_param *p) { return raised += p->sched_priority; }
#define getpriority(which, who) nice_of_all
#define sched_getscheduler(who) SCHED_OTHER
#define sched_setscheduler(who, policy, param) ((policy) == (SCHED_RR | SCHED_RESET_ON_FORK) ? raise(param) : 99)
""" + "\n".join(lines[:lines.index("}") + 1]) + """
static void *thread(void *unused) { bird_sound_thread(); bird_sound_thread(); return unused; }
static int all(void) {
    pthread_t t;
    raised = 0;
    thread(NULL);
    if (raised || pthread_create(&t, NULL, thread, NULL) || pthread_join(t, NULL)) return -1;
    return raised;
}
int main(void) {
    int usual = all();
    nice_of_all = -20;
    return usual || all() != 5;
}
""")
    if sys.platform == "linux":
        subprocess.run([os.environ.get("CC", "cc"), "-Wall", "-Werror", "-pthread", source, "-o", program], check=True)
        assert subprocess.run([program]).returncode == 0, "the wrong thread is raised"
assert conf.count("{") == conf.count("}") and conf.count("[") == conf.count("]")

header = (SYSTEM / "bird-audio.h").read_text()
audio = (SYSTEM / "audio.sh").read_text()
profile = re.search(r'BIRD_CODEC_PROFILE "([^"]+)"', header)[1]
assert f'"$sets/{profile}"' in audio
assert 'spa_streq(card->name, BIRD_CODEC_CARD)' in (SYSTEM / "bird-audio.c").read_text()

console = (SYSTEM / "console.sh").read_text()
assert "/recipe/bird-audio.c" in console and "/recipe/bird-pipewire.conf" in console
assert "usr/share/pipewire/bird.conf" in console
# No sound program loads D-Bus, GLib or libsystemd at a game's start (docs/AUDIO_SESSION.md).
assert "support.dbus     = false" in conf and "support.dbus     = false/' usr/share/pipewire/client.conf" in console
recipe = (SYSTEM / "buildroot.patch").read_text()
for line in ("PIPEWIRE_CONF_OPTS += -Dgsettings=disabled", "--disable-systemd", "PULSEAUDIO_CONF_OPTS += -Dsystemd=disabled",
             "PULSEAUDIO_CONF_OPTS += -Ddbus=disabled", "SEATD_CONF_OPTS += -Dlibseat-logind=disabled"):
    assert re.search(rf"^\+\s*{re.escape(line)}", recipe, re.M), line

# One audio process. bird-init starts the daemon with this config beside the
# job that powers the codec up, and calls it ready at the Pulse socket. The
# module waits for that job before it probes the card; nothing else does.
table = (SYSTEM / "bird-init.h").read_text()
services = {m[1]: m[2] for m in re.finditer(r'\{ \.name = "([^"]+)"(.*?)\},?\n(?=\s*(?:\{|/\*|#|\}))', table, re.S)}
assert len(services) == table.count('{ .name = "'), sorted(services)
pipewire = services["pipewire"]
assert "exec /usr/bin/pipewire -c bird.conf" in pipewire, pipewire
assert '.after = "bird-mounts bird-dev"' in pipewire, pipewire
# It ends with 0 on a stray TERM, and nothing else would bring the sound back.
assert ".restart = ALWAYS, .restart_ms = 1000" in pipewire, pipewire
command = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', pipewire[pipewire.index("ARGV("):pipewire.index(".restart")]))
assert re.search(r"/dev/null & h=\$!; \}; export BIRD_CODEC_JOB=\$h; .*exec /usr/bin/pipewire", command), command
assert 'getenv("BIRD_CODEC_JOB")' in (SYSTEM / "bird-audio.c").read_text()
assert "bird-codec" not in services
# Applications are ready without sound.
assert "pipewire" not in re.search(r'\.after = "([^"]*)"', services["rocknix-autostart"])[1].split()
assert '.ready_path = "/var/run/0-runtime-dir/pulse/native"' in pipewire, pipewire
assert "wireplumber" not in services and "pipewire-pulse" not in services, sorted(services)
# Headset audio keeps its own WirePlumber, started with bluetoothd.
assert '"/usr/bin/wireplumber", "-p", "bluetooth"' in services["wireplumber-bluetooth"]
# Every service named in an order or requirement exists.
for name, body in services.items():
    for field in re.findall(r'\.(?:after|requires) = "([^"]*)"', body):
        for other in field.split():
            assert other in services, (name, other)

# Nothing may ask bird-init for the services that no longer exist: its
# systemctl answers "unknown" and the caller fails.
STOCK = REPO / "kernel/rocknix/stock-root"
for path in [SYSTEM / "bird-run.h", SYSTEM / "check-run.py", SYSTEM / "check-system.py", SYSTEM / "trial.py",
             STOCK / "run-content.sh", STOCK / "bird-volume.sh", STOCK / "capture-boot-state.sh"]:
    for line in path.read_text().splitlines():
        if "/comm" in line:     # check-system.py: that neither process runs
            continue
        assert not re.search(r"\bwireplumber\b(?!-bluetooth)|pipewire-pulse", line), (path.name, line)
assert '{ "pipewire.service" }' in (SYSTEM / "bird-run.h").read_text()

# Boot reads the session, not the processes it replaced.
order = (SYSTEM / "system-boot-order.txt").read_text().split()
for name in ("usr/share/pipewire/bird.conf", "usr/lib/pipewire-0.3/libpipewire-module-bird-audio.so"):
    assert name in order, name
assert not [n for n in order if "wireplumber" in n or n in ("usr/share/pipewire/pipewire.conf", "usr/share/pipewire/pipewire-pulse.conf")]
# RetroArch's own buffer (bird-pipewire.patch): the sizes as built, taken from
# the patch. From 64 ms up nothing may differ from a quarter and the whole.
# Below, one graph cycle and one missed 60 Hz refresh fit in what rate control
# keeps, down to 40 ms, and a 50 Hz picture always finds room.
added = "\n".join(line[1:] for line in (SYSTEM / "bird-pipewire.patch").read_text().splitlines()
                  if line.startswith("+") and not line.startswith("+++"))
# The thread the whole graph waits for runs in real time, also on 1.2.8.
assert re.search(r'pw_context_new\([^;]*PW_KEY_CONFIG_NAME, "client-rt\.conf"', added)
sizes = re.search(r"^static void pwire_sizes\(.*?^\}", added, re.M | re.S)[0]
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp) / "sizes.c"
    source.write_text("""#include <assert.h>
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
""" + sizes + """
int main(void)
{
    static const unsigned rates[] = {48000, 44100, 96000};
    for (unsigned i = 0; i < 3; i++)
        for (unsigned ms = 1; ms <= 512; ms++) {
            unsigned rate = rates[i], take, room, power = 1, half = ms * rate / 2000;
            pwire_sizes(ms, rate, &take, &room);
            while (power * 2 <= take)
                power *= 2;
            if (ms >= 64) {
                assert(take == ms * rate / 1000 / 4 && room == ms * rate / 1000);
                continue;
            }
            assert(take >= rate * 128 / 48000);
            assert(room >= half + rate / 50 + take && room >= ms * rate / 1000);
            if (ms >= 40)
                assert(half >= power + rate / 60);
            if (rate == 48000)
                assert(ms != 48 || power == 256), assert(ms != 40 || power == 128);
        }
    return 0;
}
""")
    probe = Path(tmp) / "sizes"
    subprocess.run([os.environ.get("CC", "clang"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-fsanitize=undefined", "-fno-sanitize-recover=all", "-o", probe, source], check=True)
    subprocess.run([probe], check=True)
# How the sound of a game that goes on begins (bird-pipewire.patch): the driver's
# own functions, fed
# with the times at which Flycast handed over sound on A (Soulcalibur going on from a
# saved position, 512 frames at 44.1 kHz each, microseconds). Today that is a
# burst, a 116 ms hole and more breaks.
begin = re.search(r"^#define PWIRE_QUICK_MS.*?^static void pwire_begin_shape\(.*?^\}", added, re.M | re.S)[0]
batches = """0 128592 141867 151658 173111 180623 187725 200976 210367 215958 229414 246560 273041 288174
304187 313283 321229 335686 347058 353122 370811 382829 388151 407872 421526 426171 436501 452164 462149 469086
487501 497677 503103 517253 528563 533500 546666 560774 566224""".split()
assert "spa_ringbuffer" not in begin
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp) / "begin.c"
    source.write_text("""#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#define MAX(a, b) ((a) > (b) ? (a) : (b))
""" + begin + """
static const int batch[] = { """ + ", ".join(batches) + """ };
#define BATCHES (int)(sizeof(batch) / sizeof(*batch))
struct result { int holes, first, left, lost; float step; };

static int cycle = 512, half = 1536, room = 3072;   /* of 64 ms */

/* A graph cycle against size a batch at 48 kHz. gap: the time
 * between batches once the recording ends, or from the start without it. */
static struct result play(bool gate, bool recorded, int size, int gap, int phase, int seconds)
{
    struct pwire_begin b = { .on = gate };
    struct result r = { .first = -1 };
    int ring = 0, next = 0;
    double due = 0;
    bool sounding = false;
    float last = 0;
    for (int64_t t = phase; t < seconds * 1000000LL; t += cycle * 125 / 6) {
        b.full = false;
        while (due <= t) {
            if (ring + size > room) {   /* a full ring makes the game wait */
                b.full = true;
                break;
            }
            ring += size;
            next++;
            due = recorded && next < BATCHES ? batch[next] : due + gap;
        }
        float out[512];
        bool hold = b.on && pwire_begin_hold(&b, 48000, ring, cycle, half);
        if (b.on && !hold)
        {
            uint32_t skip = pwire_begin_skip(&b, 48000, ring, half);
            ring -= skip;
            r.lost += skip;
        }
        int n = hold ? 0 : ring < cycle ? ring : cycle;
        ring -= n;
        for (int i = 0; i < cycle; i++)
            out[i] = i < n ? 0.5f : 0.0f;
        if (b.on && n && b.steady < 7200)
            r.lost += n;
        if (b.on && n)
            pwire_begin_shape(&b, 48000, out, n, 1);
        for (int i = 0; i < cycle; i++) {
            if (out[i] != 0 && r.first < 0)
                r.first = t / 1000 + i / 48;
            if (sounding && out[i] == 0 && last != 0)
                r.holes++;
            sounding |= out[i] != 0;
            float step = out[i] > last ? out[i] - last : last - out[i];
            r.step = step > r.step ? step : r.step;
            last = out[i];
        }
    }
    r.left = ring;
    return r;
}

int main(void)
{
    int most[5] = { 0 };
    for (int phase = 0; phase < 10667; phase += 97) {
        struct result old = play(false, true, 557, 11610, phase, 3), now = play(true, true, 557, 11610, phase, 3);
        assert(old.holes >= 2 && old.step == 0.5f);
        assert(!now.holes && now.step < 0.001f);
        assert(now.first >= 250 && now.first <= 700);
        /* No more is waiting in play than the half, a picture and a batch. */
        assert(now.left <= 1536 + 800 + 557);
        /* A game that keeps up loses nothing and starts with its second picture.
         * Batch and gap: Flycast, a Game Boy, 60 Hz, 50 Hz, 30 Hz. */
        static const int light[][2] = { { 557, 11604 }, { 803, 16729 }, { 800, 16666 }, { 960, 20000 }, { 1602, 33375 } };
        for (int i = 0; i < 5; i++) {
            old = play(false, false, light[i][0], light[i][1], phase, 3);
            now = play(true, false, light[i][0], light[i][1], phase, 3);
            assert(!now.lost && now.step < 0.001f + 0.5f * (now.holes > 0));
            assert(now.holes <= old.holes);
            int later = now.first - old.first;
            assert(later >= 0 && later <= (i == 0 ? 33 : i == 4 ? 44 : 23));
            most[i] = later > most[i] ? later : most[i];
        }
        /* One that never keeps up is heard after the limit. */
        struct result slow = play(true, false, 557, 23220, phase, 3);
        assert(slow.first >= 0 && slow.first <= 1050);
    }
    /* A batch that finds no room must not wait for the limit. */
    struct pwire_begin b = { .on = true, .behind = true };
    assert(pwire_begin_hold(&b, 48000, 1500, 512, 1536));
    b.full = true;
    assert(!pwire_begin_hold(&b, 48000, 1500, 512, 1536));
    struct result now = play(true, true, 557, 11610, 0, 3);
    /* 48 ms, for light systems: a game that keeps up loses nothing there either. */
    cycle = 256, half = 1152, room = 2688;
    for (int phase = 0; phase < 5333; phase += 97) {
        static const int light[][2] = { { 803, 16742 }, { 799, 16639 }, { 800, 16666 }, { 960, 20000 } };
        for (int i = 0; i < 4; i++) {
            struct result low = play(true, false, light[i][0], light[i][1], phase, 3);
            assert(!low.lost && !low.holes && low.step < 0.001f && low.left <= 1152 + 800 + 960);
        }
    }
    cycle = 512, half = 1536, room = 3072;
    printf("sound begins %d ms after the first batch when Flycast goes on\\n", now.first);
    printf("one that keeps up begins at most %d, %d, %d, %d, %d ms later than without\\n",
           most[0], most[1], most[2], most[3], most[4]);
    return 0;
}
""")
    probe = Path(tmp) / "begin"
    subprocess.run([os.environ.get("CC", "clang"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-fsanitize=undefined,address", "-fno-sanitize-recover=all", "-o", probe, source], check=True)
    subprocess.run([probe], check=True)
# Only a game that goes on asks for this.
assert re.findall(r"begin\.on\s*=\s*true", added) == ["begin.on     = true"]
resume = (SYSTEM / "bird-resume.h").read_text()
assert 'Resume applied.\\n");\n#ifdef HAVE_PIPEWIRE\n      pwire_resumed = true;' in resume
# Buffers below 64 ms are for the handheld's own outputs only.
settle = re.search(r"^static void pwire_settle\(.*?^\}", added, re.M | re.S)[0]
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp) / "settle.c"
    source.write_text("""#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#define MAX(a, b) ((a) > (b) ? (a) : (b))
struct string_list { struct { const char *data; } elems[2]; size_t size; };
typedef struct { struct string_list *devicelist; } core;
typedef struct { core *pw; unsigned latency; bool settled; } pipewire_audio_t;
""" + settle + """
static unsigned with(const char *second, unsigned latency)
{
    struct string_list list = { { { "alsa_output.platform-5096000.codec" }, { second } }, second ? 2 : 1 };
    core pw = { &list };
    pipewire_audio_t audio = { &pw, latency, false };
    pwire_settle(&audio);
    list.elems[0].data = "bluez_output.later";   /* a new connection keeps the size */
    pwire_settle(&audio);
    return audio.latency;
}
int main(void)
{
    assert(with(NULL, 48) == 48 && with(NULL, 64) == 64 && with("alsa_output.platform-hdmi", 48) == 48);
    assert(with("bluez_output.00_11", 48) == 64 && with("alsa_output.usb-Headset", 48) == 64);
    assert(with("bluez_output.00_11", 80) == 80);
    core none = { NULL };
    pipewire_audio_t audio = { &none, 48, false };
    pwire_settle(&audio);
    assert(audio.latency == 48);
    return 0;
}
""")
    probe = Path(tmp) / "settle"
    subprocess.run([os.environ.get("CC", "clang"), "-std=c11", "-Wall", "-Wextra", "-Werror", "-o", probe, source], check=True)
    subprocess.run([probe], check=True)
print("PASS bird-audio")
