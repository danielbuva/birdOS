#!/usr/bin/env python3
"""tools/a53/frame_power.py and tools/a53/frame-rest.c (docs/FRAME_POWER.md).

The model's sums, and the lab program on a pretend handheld: it must find the
saving that the pretend chip has, say KILLED when the step up comes late or the
saving is too small, stop at heat, and put the governor and the cores back
whatever ends it. The pretend handheld keeps its own time, so a sleep costs
nothing and no result hangs on how busy this computer is. Nothing here says
what a real handheld draws.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/a53"))
import frame_power as fp

CPU = "sys/devices/system/cpu/cpufreq/policy0/"
OFFERED = "480000 720000 1008000 1104000 1200000 1320000 1416000"
CORE_MW, MC_PER_MW, SWITCH_US, CHANGE_US = 350.0, 25.0, 900.0, 100.0

# Time belongs to the pretend handheld: each spin spends a fixed number of
# virtual cycles at the current step, and time jumps when every thread sleeps.
# The real loop still compiles unmodified below, but its host CPU timing is not
# a model of the handheld's cycle cost. A slow disk is not a late frame.
# Heat follows the draw with a delay and is read in the real sensor's steps of 0.081 degrees. A voltage is read at one instant: it sags
# only if the work was running just then.
FAKE = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <math.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define TOP 1416000.0
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t moved = PTHREAD_COND_INITIALIZER;
static long long virtual_ns, born, targets[8], busy_from, busy_to;
static int threads, sleeping, speed_fd = -1;
static pid_t owner;
static __thread int me = -1;
static __thread long long woke;
static double khz = TOP, heat_mw;
static unsigned ups;
static unsigned long long seed = 88172645463325252ull;

/* The pretend chip, from the test: read once, because every read costs time that counts. */
static struct { double core, idle, saved, tau, switch_us, slow_every, slow_us, die_at, per_mw, drift, hot_at,
    battery_ohm, cable_ohm, game_at; int set; } chip;
static double env(const char *name, double or) { const char *v = getenv(name); return v ? atof(v) : or; }
static void describe(void)
{
    chip.core = env("FAKE_CORE_MW", 350); chip.idle = env("FAKE_IDLE_MW", 60); chip.saved = env("FAKE_SAVED_MW", 20);
    chip.tau = env("FAKE_TAU_S", 1) * 1e9; chip.switch_us = env("FAKE_SWITCH_US", 900);
    chip.slow_every = env("FAKE_SLOW_EVERY", 4e9); chip.slow_us = env("FAKE_SLOW_US", 2600);
    chip.die_at = env("FAKE_DIE_AT_S", 0); chip.per_mw = env("FAKE_MC_PER_MW", 25); chip.drift = env("FAKE_DRIFT_MC_S", 0);
    chip.hot_at = env("FAKE_HOT_AT_S", 0); chip.battery_ohm = env("FAKE_BATTERY_OHM", 0);
    chip.cable_ohm = env("FAKE_CABLE_OHM", 0.3); chip.game_at = env("FAKE_GAME_AT_S", 0); chip.set = 1;
}
static double noise(void) { seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17; return (double)(seed >> 11) / 9007199254740992.0; }
static double power(int busy)
{
    int low = khz < TOP;
    return busy * chip.core * khz / TOP * (low ? 0.9 * 0.9 / 1.1 / 1.1 : 1) + chip.idle - (low ? chip.saved : 0);
}
static void advance(long long ns, int busy)
{
    if (ns <= 0)
        return;
    if (busy) { busy_from = virtual_ns; busy_to = virtual_ns + ns; }
    heat_mw += (power(busy) - heat_mw) * (1 - exp(-(double)ns / chip.tau));
    virtual_ns += ns;
    if (sleeping)
        pthread_cond_broadcast(&moved);
}
/* With the lock. The first thread is the game; the meters' thread is free. */
static void enter(void)
{
    if (owner != getpid()) {
        if (!owner) { describe(); virtual_ns = born = 1000000000; heat_mw = power(0); }
        owner = getpid();
    }
    if (me < 0)
        me = threads++;
}
/* A test-only substitute for the real arithmetic loop. Calibration and all
 * window, clock, meter, restoration and verdict code still run unchanged.
 * One nanosecond per loop turn at TOP is an arbitrary fixed model unit. */
void fake_spin(long long loops)
{
    pthread_mutex_lock(&lock);
    enter();
    if (me != 0 || loops < 0) abort();
    advance((long long)(loops * TOP / khz), 1);
    pthread_mutex_unlock(&lock);
}
static void sleep_to(long long target)
{
    targets[me] = target;
    sleeping++;
    while (virtual_ns < target) {
        long long first = target;
        for (int i = 0; i < threads; i++)
            if (targets[i] && targets[i] < first)
                first = targets[i];
        if (sleeping == threads && first > virtual_ns)
            advance(first - virtual_ns, 0);
        if (virtual_ns < target)
            pthread_cond_wait(&moved, &lock);
    }
    targets[me] = 0;
    sleeping--;
    woke = target;
}
int fake_clock_gettime(clockid_t id, struct timespec *t)
{
    pthread_mutex_lock(&lock);
    enter();
    t->tv_sec = virtual_ns / 1000000000;
    t->tv_nsec = virtual_ns % 1000000000;
    pthread_mutex_unlock(&lock);
    return 0;
}
int fake_clock_nanosleep(clockid_t id, int flags, const struct timespec *t, struct timespec *left)
{
    pthread_mutex_lock(&lock);
    enter();
    sleep_to(t->tv_sec * 1000000000ll + t->tv_nsec);
    pthread_mutex_unlock(&lock);
    return 0;
}
/* A step change: some work of its own, then the wait for voltage and clock. */
ssize_t fake_pwrite(int fd, const void *from, size_t size, off_t at)
{
    if (fd == speed_fd) {
        char text[32] = "";
        memcpy(text, from, size < sizeof(text) - 1 ? size : sizeof(text) - 1);
        double to = atof(text);
        pthread_mutex_lock(&lock);
        enter();
        if (to != khz) {
            long long took = (long long)(chip.switch_us * 1000 * (0.95 + 0.1 * noise()));
            if (to > khz && ++ups % (unsigned)chip.slow_every == 0)
                took = (long long)(chip.slow_us * 1000);
            long long until = virtual_ns + took;
            advance(100000, 1);
            if (to < khz)
                khz = to;                       /* down: the clock falls first */
            sleep_to(until);
            khz = to;
        }
        if (chip.die_at > 0 && virtual_ns - born > chip.die_at * 1e9)
            abort();
        pthread_mutex_unlock(&lock);
    }
    ssize_t done = pwrite(fd, from, size, at);
    return done;
}
static void renew(const char *path, long long value)
{
    FILE *f = fopen(path, "w");
    if (f) { fprintf(f, "%lld\n", value); fclose(f); }
}
/* Somebody starts a game: its record appears and the game's governor takes the clock. */
static void start_game(const char *path)
{
    char name[512];
    int root = (int)(strstr(path, "/sys/class/thermal") - path);
    FILE *f;
    snprintf(name, sizeof(name), "%.*s/sys/devices/system/cpu/cpufreq/policy0/scaling_governor", root, path);
    if ((f = fopen(name, "w"))) { fputs("performance\n", f); fclose(f); }
    snprintf(name, sizeof(name), "%.*s/run/bird/content-session.pid", root, path);
    if ((f = fopen(name, "w"))) { fputs("1\n", f); fclose(f); }
}
int fake_open(const char *path, int flags, ...)
{
    mode_t mode = 0;
    if (flags & O_CREAT) { va_list a; va_start(a, flags); mode = va_arg(a, mode_t); va_end(a); }
    const char *zone = strstr(path, "/thermal_zone");
    int volts = strstr(path, "battery/voltage_now") ? 1 : strstr(path, "axp20x-usb/voltage_now") ? 2 : 0;
    if (((zone && strstr(zone, "/temp")) || volts) && !getenv("FAKE_FROZEN")) {
        pthread_mutex_lock(&lock);
        enter();
        double seconds = (virtual_ns - born) / 1e9, value;
        if (!volts) {
            int n = zone[13] - '0';
            value = 40000 + 500 * n + chip.per_mw * heat_mw * (n ? 0.5 : 1) + chip.drift * seconds;
            if (chip.hot_at > 0 && seconds > chip.hot_at)
                value = 90000;
            if (chip.game_at > 0 && seconds > chip.game_at) {
                chip.game_at = 0;
                start_game(path);
            }
            value = floor(value / 81 + noise()) * 81;
        } else {
            double mw = power(woke > busy_from && woke <= busy_to);
            value = volts == 1 ? 3950000 - mw / 3.9 * chip.battery_ohm * 1000
                               : 5050000 - mw / 5.0 * chip.cable_ohm * 1000;
            value = floor(value / 1000 + noise()) * 1000;
        }
        pthread_mutex_unlock(&lock);
        renew(path, (long long)value);
    }
    int fd = openat(AT_FDCWD, path, flags, mode);
    if (fd >= 0 && (flags & O_ACCMODE) == O_WRONLY && strstr(path, "scaling_setspeed"))
        speed_fd = fd;
    return fd;
}
"""

cc = shutil.which("cc")
LAB = sys.platform.startswith("linux") and cc is not None
if not LAB:
    print("skip - the lab program needs Linux and a C compiler")


class Model(unittest.TestCase):
    """frame_power.py: the sums that docs/FRAME_POWER.md quotes."""

    @classmethod
    def setUpClass(cls):
        cls.bins = fp.steps()
        cls.rows = fp.STUDIED
        cls.table = fp.table(cls.rows, draws=600)

    def test_steps_are_the_launch_owners(self):
        self.assertEqual(self.bins[5], [(480000, 900000), (720000, 900000), (1008000, 950000), (1104000, 1000000),
                                        (1200000, 1050000), (1320000, 1100000), (1416000, 1150000)])
        self.assertEqual([khz for khz, _ in self.rows], [khz for khz, _ in self.bins[5]])
        self.assertEqual(fp.useful(self.rows), [(1008000, 900000), (1104000, 950000), (1200000, 1020000),
                                                (1416000, 1100000)])
        # Each bin's lowest voltage ends at the step bird-perf.h would pick with no floor.
        self.assertEqual([fp.useful(self.bins[b])[0][0] for b in range(6)],
                         [936000, 792000, 936000, 936000, 600000, 720000])
        self.assertNotIn(1512000, [khz for rows in self.bins.values() for khz, _ in rows])

    def test_a_step_is_worth_its_voltage_squared(self):
        w = fp.worth((1008000, 900000), (1416000, 1100000))
        self.assertAlmostEqual(w["cycle"], 0.6694, places=4)
        self.assertAlmostEqual(w["speed"], 0.7119, places=4)
        self.assertAlmostEqual(w["leak"], 0.5)
        # Inside one voltage a slower clock saves nothing for a cycle.
        self.assertEqual(fp.worth((480000, 900000), (1416000, 1100000))["cycle"], w["cycle"])

    def test_the_fits_are_the_measured_times(self):
        # GAMING_STACK.md, "CPU time a picture": ms at 1416, 1200, 1008 and 720 MHz.
        for key, times in (("light", (2.1, 2.3, 2.6, 3.3)), ("middle", (8.3, 9.4, 10.8, None)),
                           ("full", (6.7, 7.6, 8.9, 11.9))):
            system = fp.SYSTEMS[key]
            for mhz, measured in zip((1416, 1200, 1008, 720), times):
                if measured is not None:
                    self.assertAlmostEqual(system["fixed"] + system["scaled"] * 1416 / mhz, measured, delta=0.1)

    def test_slack_is_spent_once(self):
        """What a slower step saves it takes from the press, ms for ms, wherever
        late reading has room. Only a rest between frames is free."""
        guess = fp.likely()
        for key in ("light", "middle"):
            system = fp.SYSTEMS[key]
            ways = fp.frame(system, guess, self.rows)
            heavier = system["heavier"][1]
            longer = system["scaled"] * heavier * (1416 / 1008 - 1)
            self.assertAlmostEqual(ways["cap"]["later_ms"], longer, places=6)
            self.assertEqual(ways["rest"]["later_ms"], 0)
            self.assertGreater(ways["cap"]["mw"], ways["rest"]["mw"])
        # schedutil picks 480 MHz for a light core: the same voltage, more delay.
        light = fp.frame(fp.SYSTEMS["light"], guess, self.rows)
        self.assertIn("480 MHz", light["schedutil"]["note"])
        self.assertGreater(light["schedutil"]["later_ms"], 2 * light["cap"]["later_ms"])
        self.assertLess(light["schedutil"]["mw"], 1.2 * light["cap"]["mw"])

    def test_heavy_systems_have_nothing(self):
        for way, entry in self.table["heavy"].items():
            self.assertEqual(entry["mw"], 0, way)
            self.assertTrue(entry["note"])

    def test_the_table_that_the_study_quotes(self):
        rest = self.table["light"]["rest"]
        self.assertTrue(0.3 < rest["pct"] < 1.5, rest)
        self.assertTrue(rest["pct_range"][0] < rest["pct"] < rest["pct_range"][1])
        self.assertLess(rest["pct_range"][1], 2.0)
        self.assertEqual(self.table["middle"]["rest"]["mw"], 0)
        for key in ("light", "middle", "full"):
            cap = self.table[key]["cap"]
            self.assertTrue(2.0 < cap["pct"] < 7.0, (key, cap))
            self.assertLess(cap["minutes"], 40)
        self.assertIn("memory", self.table["light"]["draft"]["note"])
        self.assertNotIn("draft", self.table["full"])
        self.assertIn("tail", self.table["full"])
        # The same draws again: the table does not move between two runs.
        self.assertEqual(fp.table(self.rows, draws=600), self.table)

    def test_more_leak_is_more_to_rest_for(self):
        system, rows = fp.SYSTEMS["light"], self.rows
        low = fp.frame(system, dict(fp.likely(), leak_mw=8, clock_mw=3), rows)["rest"]["mw"]
        high = fp.frame(system, dict(fp.likely(), leak_mw=60, clock_mw=20), rows)["rest"]["mw"]
        self.assertLess(low, high)
        # With nothing to save while idle the changes cost more than they bring.
        none = fp.frame(system, dict(fp.likely(), leak_mw=0.001, clock_mw=0.001, switch_ms=0.2), rows)["rest"]
        self.assertEqual(none["mw"], 0)

    def test_the_model_holds_what_b_measured(self):
        seen = fp.known(self.rows)
        self.assertTrue(seen["mv"][0] < 2.9 < seen["mv"][2])
        self.assertTrue(40 < seen["mw"] < 120)

    def test_every_bin_has_a_table(self):
        for b in range(6):
            out = fp.table(self.bins[b], draws=50)
            self.assertGreaterEqual(out["light"]["cap"]["mw"], 0)
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(fp.main(["steps"]), 0)
        self.assertEqual(said.getvalue().count("\nbin "), 6)
        self.assertIn("720* MHz 0.90 V", said.getvalue())


@unittest.skipUnless(LAB, "the lab program needs Linux and a C compiler")
class Lab(unittest.TestCase):
    """frame-rest on the pretend handheld."""

    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        work = Path(cls.temp.name)
        (work / "fake.c").write_text(FAKE)
        subprocess.run([cc, "-c", "-O1", "-w", work / "fake.c", "-o", work / "fake.o"], check=True)
        # Adapt only the known arithmetic loop, in a disposable test copy.
        # Fail on source changes instead of silently replacing other code.
        source = (ROOT / "tools/a53/frame-rest.c").read_text()
        spin = """static void spin(long long loops)
{
    unsigned long long x = 88172645463325252ull;
    for (long long i = 0; i < loops; i++) {
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
    }
    sink = x;
}"""
        if source.count(spin) != 1:
            raise AssertionError("frame-rest work loop changed; review the model")
        model = """extern void fake_spin(long long loops);
static void spin(long long loops)
{
    fake_spin(loops);
    sink = (unsigned long long)loops;
}"""
        (work / "frame-rest-model.c").write_text(source.replace(spin, model, 1))
        subprocess.run([cc, "-c", "-O2", "-U_FORTIFY_SOURCE", "-Wall", "-Wextra", "-Werror",
                        "-Dopen=fake_open", "-Dpwrite=fake_pwrite", "-Dclock_gettime=fake_clock_gettime",
                        "-Dclock_nanosleep=fake_clock_nanosleep", f"-I{ROOT / 'tools/a53'}",
                        work / "frame-rest-model.c", "-o", work / "rest.o"], check=True)
        subprocess.run([cc, work / "fake.o", work / "rest.o", "-pthread", "-lm", "-o", work / "frame-rest"], check=True)
        # And as it is built for a unit: every warning an error, nothing renamed.
        subprocess.run([cc, "-O2", "-pthread", "-Wall", "-Wextra", "-Werror", ROOT / "tools/a53/frame-rest.c",
                        "-o", work / "plain"], check=True)
        cls.tool = work / "frame-rest"
        cls.plain = work / "plain"

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for path, text in {
            CPU + "scaling_governor": "ondemand", CPU + "scaling_setspeed": "<unsupported>",
            CPU + "scaling_available_governors": "conservative ondemand userspace powersave performance schedutil",
            CPU + "scaling_available_frequencies": OFFERED, CPU + "scaling_max_freq": "1416000",
            CPU + "stats/time_in_state": "480000 1\n1008000 2\n1416000 3", CPU + "stats/total_trans": "7",
            "sys/devices/system/cpu/cpu2/online": "1", "sys/devices/system/cpu/cpu3/online": "1",
            "sys/devices/system/cpu/online": "0-3",
            "sys/class/power_supply/battery/capacity": "68", "sys/class/power_supply/battery/health": "Good",
            "sys/class/power_supply/battery/status": "Not charging",
            "sys/class/power_supply/battery/voltage_now": "3950000",
            "sys/class/power_supply/battery/current_now": "449000",
            "sys/class/power_supply/axp20x-usb/online": "1", "sys/class/power_supply/axp20x-usb/voltage_now": "5050000",
            "run/bird/x": "",
        }.items():
            self.put(path, text)
        for zone in range(4):
            self.put(f"sys/class/thermal/thermal_zone{zone}/temp", "41000")
            self.put(f"sys/class/thermal/thermal_zone{zone}/type", f"zone{zone}")

    def put(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text + "\n")

    def get(self, path):
        return (self.root / path).read_text().split("\n")[0]

    def run_tool(self, *args, tool=None, **fake):
        env = dict(os.environ, **{f"FAKE_{name.upper()}": str(value) for name, value in fake.items()})
        done = subprocess.run([tool or self.tool, "--root", self.root, *args], env=env, capture_output=True, text=True,
                              timeout=300)
        return done, json.loads(done.stdout) if done.stdout.strip() else None

    def as_found(self):
        self.assertEqual(self.get(CPU + "scaling_governor"), "ondemand")
        for core in (2, 3):
            self.assertEqual(self.get(f"sys/devices/system/cpu/cpu{core}/online"), "1")

    PLAN = ("--seconds", "8", "--settle", "3", "--work-us", "500")
    FIRST = ["top", "low", "frame", "low", "frame", "top", "frame", "top", "low",
             "top", "frame", "low", "frame", "low", "top", "low", "top", "frame"]

    def test_no_arm_is_favoured_by_the_order(self):
        """Every arm follows each of the others three times, stands in each
        place of an order twice, and has the same mean time."""
        done, run = self.run_tool("--seconds", "2", "--settle", "1")
        self.assertEqual(done.returncode, 0, done.stderr)
        windows = run["windows"]
        self.assertEqual([w["arm"] for w in windows], self.FIRST)
        self.assertEqual([w["block"] for w in windows], [i // 3 for i in range(18)])
        self.assertEqual([w["after"] for w in windows], ["frame"] + self.FIRST[:-1])
        for arm in ("top", "low", "frame"):
            mine = [i for i, w in enumerate(windows) if w["arm"] == arm]
            self.assertEqual(sum(mine), 51, arm)
            self.assertEqual(sorted(i % 3 for i in mine), [0, 0, 1, 1, 2, 2], arm)
            before = sorted(windows[i]["after"] for i in mine)
            self.assertEqual(before, sorted(3 * [other for other in ("top", "low", "frame") if other != arm]), arm)

    def test_finds_the_saving_the_chip_has(self):
        """An idle chip that draws 40 mW less at the lowest voltage: the
        thermometer must say so in busy cores, drift or not. Three runs as a
        unit would make them, read together."""
        plan = (*self.PLAN[:-1], "1000")
        done, run = self.run_tool(*plan, "--label", "pays", saved_mw=40, drift_mc_s=3)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((run["ended"], run["restored"], run["label"], run["version"]), ("ok", True, "pays", 2))
        self.assertEqual(run["unit"], dict(run["unit"], top_khz=1416000, top_uv=1150000, low_khz=720000,
                                           low_uv=900000, governor="ondemand"))
        self.as_found()
        done, second = self.run_tool(*plan, "--arms", "top,frame,rest", saved_mw=40, drift_mc_s=3)
        self.assertEqual(done.returncode, 0, done.stderr)
        done, third = self.run_tool(*plan, "--arms", "top,frame,cap", saved_mw=40, drift_mc_s=-2)
        self.assertEqual(done.returncode, 0, done.stderr)
        for w in run["windows"] + second["windows"] + third["windows"]:
            self.assertGreaterEqual(w["samples"], 15, w["arm"])
            self.assertGreaterEqual(w["volts"], 3, w["arm"])
            self.assertEqual(w["frames"] > 0, w["arm"] in ("frame", "rest", "cap"))
            self.assertEqual(w["late"], 0)
        def work(run, arm):
            """The middle of the six windows: this computer may be busy for one of them."""
            return statistics.median(w["sprint_ns"]["p50"] for w in run["windows"] if w["arm"] == arm)

        rest = next(w for w in second["windows"] if w["arm"] == "rest")
        self.assertAlmostEqual(next(w for w in second["windows"] if w["arm"] == "frame")["frames"], 300, delta=2)
        self.assertAlmostEqual(work(second, "frame"), 1000000, delta=100000)
        self.assertEqual((rest["up_ns"]["n"], rest["down_ns"]["n"]), (rest["frames"], rest["frames"]))
        self.assertAlmostEqual(rest["up_ns"]["p50"], SWITCH_US * 1000, delta=60000)
        # After a rest the work runs at the top step again; under the cap it takes 1416/1008 as long.
        self.assertAlmostEqual(work(second, "rest"), work(second, "frame"), delta=60000)
        self.assertAlmostEqual(work(third, "cap") / work(third, "frame"), 1416 / 720, delta=0.08)

        found = fp.judge([run, second, third])
        zone = found["meters"]["zone"]
        self.assertTrue(zone["trusted"], zone)
        self.assertEqual(zone["orders"], 18)
        duty = found["duty"]
        # The loop's own work beside the known work makes the yardstick a little long.
        self.assertAlmostEqual(zone["yardstick"], duty * CORE_MW * MC_PER_MW / 1000, delta=0.06)
        self.assertAlmostEqual(zone["cores"]["low"], 40 / CORE_MW, delta=0.015)
        self.assertLess(zone["cores_error"]["low"], 0.01)
        # Resting: low from the end of the work to the end of the step up, less two changes' own work.
        period = run["plan"]["period_ns"] / 1e6
        low_ms = period - 1.0 - (1.5 - SWITCH_US / 1000)
        expect = (40 * low_ms / period - 2 * CORE_MW * CHANGE_US / 1000 / period) / CORE_MW
        self.assertAlmostEqual(zone["cores"]["rest"], expect, delta=0.015)
        self.assertAlmostEqual(zone["cores"]["cap"], 40 / CORE_MW + duty * (1 - 0.81 / 1.21), delta=0.015)
        self.assertIn("ALIVE", found["verdict"])
        self.assertIn("The step up is in time", found["verdict"])
        self.assertLess(abs(found["carried"]), 0.08)
        # On the cable the battery carries nothing: its voltage must not be believed.
        self.assertFalse(found["meters"]["battery_mv"]["trusted"])
        # The measured saving replaces the guess in the table.
        measured = fp.guesses_from(found)
        table = fp.table(fp.STUDIED, draws=200, guesses=measured)
        self.assertGreater(table["light"]["rest"]["mw"], fp.table(fp.STUDIED, draws=200)["light"]["rest"]["mw"])
        text = fp.text_read(found)
        self.assertIn("of a busy core", text)
        # The first run alone already says whether the second is worth making.
        self.assertIn("GO ON to the rest arm", fp.judge([run])["verdict"])
        # Another amount of work, or other steps, is another experiment.
        other = dict(third, plan=dict(third["plan"], work_us=2000))
        self.assertIn("not the same work", fp.judge([run, other])["verdict"])

    def test_heat_left_from_the_arm_before_cancels(self):
        """A thermometer that needs 3 seconds where a window counts from its
        third: a window holds 18% of the arm before. The order of the arms
        takes that out of the answer, and the reader says how much it was."""
        done, run = self.run_tool(*self.PLAN, saved_mw=40, tau_s=3)
        self.assertEqual(done.returncode, 0, done.stderr)
        found = fp.judge([run])
        zone = found["meters"]["zone"]
        self.assertTrue(zone["trusted"], zone)
        self.assertAlmostEqual(found["carried"], 0.18, delta=0.05)
        # Every difference is smaller by the same share, so their ratio stands.
        self.assertLess(zone["yardstick"], 0.85 * found["duty"] * CORE_MW * MC_PER_MW / 1000)
        self.assertAlmostEqual(zone["cores"]["low"], 40 / CORE_MW, delta=0.02)
        self.assertIn("GO ON to the rest arm", found["verdict"])
        self.assertRegex(fp.text_read(found), r"a window still held 1\d% of the arm before")
        # Slower still, and no order can save it: no answer instead of a wrong one.
        done, run = self.run_tool(*self.PLAN, saved_mw=40, tau_s=8)
        found = fp.judge([run])
        self.assertGreater(found["carried"], fp.CARRIED)
        self.assertIn("No verdict on power: a window still held", found["verdict"])
        self.assertIn("--seconds 16 --settle 6", found["verdict"])

    def test_too_small_to_be_worth_it(self):
        done, run = self.run_tool(*self.PLAN, "--arms", "top,frame,rest", saved_mw=6)
        self.assertEqual(done.returncode, 0, done.stderr)
        found = fp.judge([run])
        self.assertTrue(found["meters"]["zone"]["trusted"])
        self.assertLess(found["meters"]["zone"]["cores"]["rest"], fp.ALIVE)
        self.assertIn("KILLED by its size: resting", found["verdict"])
        self.as_found()

    def test_the_first_run_says_whether_to_go_on(self):
        """As it is run first: three arms and twelve step changes."""
        for saved, word in ((40, "GO ON to the rest arm"), (6, "KILLED by its size: an idle chip")):
            done, run = self.run_tool(*self.PLAN, saved_mw=saved)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual([w["arm"] for w in run["windows"]], self.FIRST)
            found = fp.judge([run])
            self.assertIn(word, found["verdict"])
            self.assertAlmostEqual(found["meters"]["zone"]["cores"]["low"], saved / CORE_MW, delta=0.015)
        # A charger that started in the middle is said, not hidden.
        run["windows"][3]["status"] = "Charging"
        self.assertIn("the charger changed", fp.text_read(fp.judge([run])))

    def test_a_result_at_the_mark_is_not_called(self):
        """Just over the mark, with orders that disagree: neither GO ON nor
        KILLED, but more rounds."""
        done, run = self.run_tool(*self.PLAN[:-1], "1000", saved_mw=fp.GO_ON * CORE_MW + 3.5)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("GO ON", fp.judge([run])["verdict"])
        for i, w in enumerate(w for w in run["windows"] if w["arm"] == "low"):
            w["zone_mc"][0] += 120 if i % 2 else -120
        found = fp.judge([run])
        self.assertTrue(found["meters"]["zone"]["trusted"])
        self.assertIn("TOO CLOSE TO CALL", found["verdict"])
        self.assertNotIn("GO ON", found["verdict"])
        self.assertNotIn("KILLED", found["verdict"])

    def test_a_late_step_up_kills_it(self):
        """Every 40th step up takes 2.6 ms where 1.5 are allowed."""
        done, run = self.run_tool(*self.PLAN, "--arms", "top,frame,rest", saved_mw=40, slow_every=40, slow_us=2600)
        self.assertEqual(done.returncode, 0, done.stderr)
        rests = [w for w in run["windows"] if w["arm"] == "rest"]
        self.assertEqual(len(rests), 6)
        self.assertTrue(all(w["late"] >= 5 for w in rests), [w["late"] for w in rests])
        self.assertAlmostEqual(max(w["late_max_ns"] for w in rests), 1100000, delta=200000)
        self.assertAlmostEqual(max(w["up_ns"]["max"] for w in rests), 2600000, delta=200000)
        found = fp.judge([run])
        self.assertTrue(found["verdict"].startswith("KILLED by the step up"), found["verdict"])
        # A longer allowance, and the same chip passes.
        done, run = self.run_tool(*self.PLAN, "--arms", "top,frame,rest", "--budget-us", "3000",
                                  saved_mw=40, slow_every=40, slow_us=2600)
        self.assertEqual(sum(w["late"] for w in run["windows"]), 0)
        self.assertIn("ALIVE", fp.judge([run])["verdict"])

    def test_the_battery_reads_it_unplugged(self):
        """0.15 ohm: 40 mW less is 1.5 mV more, read at instants that have
        nothing to do with the frame."""
        done, run = self.run_tool("--seconds", "30", "--settle", "3", "--rounds", "2", "--arms", "top,low",
                                  saved_mw=40, battery_ohm=0.15)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([w["arm"] for w in run["windows"]], 2 * ["top", "low", "low", "top"])
        found = fp.judge([run])
        raw = found["meters"]["battery_mv"]["raw"]["low"]
        self.assertEqual(raw["orders"], 4)
        self.assertAlmostEqual(raw["mean"], 40 / 3.9 * 0.15, delta=0.3)
        self.assertIn("mW over 0.15 ohm", fp.text_read(found, ohm=0.15))
        self.assertIn("No verdict on power", found["verdict"])     # no known work in this run

    def test_stops_at_heat_and_puts_back(self):
        done, run = self.run_tool(*self.PLAN, "--arms", "top,low,park", hot_at_s=20)
        self.assertEqual(done.returncode, 1)
        self.assertEqual((run["ended"], run["restored"], run["governor_after"]),
                         ("a thermometer reached 85 degrees", True, "ondemand"))
        self.assertLess(len(run["windows"]), 3)
        self.as_found()
        self.assertTrue(fp.judge([run])["verdict"].startswith("No verdict"))

    def test_a_game_that_starts_keeps_its_own_governor(self):
        """Its start writes `performance`. Putting the menu's governor back
        over that would slow the game for as long as it runs."""
        done, run = self.run_tool(*self.PLAN, "--arms", "top,low,park", game_at_s=20)
        self.assertEqual(done.returncode, 1)
        self.assertEqual((run["ended"], run["restored"], run["governor_after"]), ("a game started", True, "performance"))
        self.assertEqual(self.get(CPU + "scaling_governor"), "performance")
        for core in (2, 3):
            self.assertEqual(self.get(f"sys/devices/system/cpu/cpu{core}/online"), "1")

    def test_a_worker_that_dies_with_cores_off_is_cleaned_up_after(self):
        """It dies at the end of the window that is not kept, which is `park`."""
        done, run = self.run_tool(*self.PLAN, "--arms", "top,rest,park", die_at_s=4)
        self.assertEqual(done.returncode, 1)
        self.assertEqual((run["ended"], run["restored"], run["windows"]), ("the working half failed", True, []))
        self.as_found()

    def test_parked_cores_come_back(self):
        done, run = self.run_tool("--seconds", "4", "--settle", "1", "--arms", "top,park")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([w["arm"] for w in run["windows"]], ["top", "park", "park", "top"])
        self.assertEqual([w["after"] for w in run["windows"]], ["top", "top", "park", "park"])
        self.as_found()

    def test_refuses_before_it_changes_anything(self):
        def refused(reason):
            done, run = self.run_tool(*self.PLAN, frozen=1)     # the files as this test wrote them
            self.assertEqual(done.returncode, 1, reason)
            self.assertIsNone(run, reason)
            self.assertIn(reason, done.stderr)
            self.assertEqual(self.get(CPU + "scaling_setspeed"), "<unsupported>")
            self.as_found()

        self.put("run/bird/content-session.pid", "1")
        refused("a game is running")
        (self.root / "run/bird/content-session.pid").unlink()
        self.put(CPU + "scaling_available_governors", "ondemand performance")
        refused("no userspace governor")
        self.put(CPU + "scaling_available_governors", "ondemand userspace performance")
        self.put("sys/class/thermal/thermal_zone1/temp", "66000")
        refused("too warm")
        self.put("sys/class/thermal/thermal_zone1/temp", "41000")
        self.put("sys/class/power_supply/battery/capacity", "19")
        refused("under 20%")
        self.put("sys/class/power_supply/battery/capacity", "68")
        self.put(CPU + "scaling_available_frequencies", OFFERED + " 1032000")      # a table we do not ship
        refused("no CPU steps")
        self.put(CPU + "scaling_available_frequencies", OFFERED)
        for bad in (("--arms", "top,warp"), ("--arms", "top,low,frame,rest"), ("--arms", "top,top"),
                    ("--seconds", "3", "--settle", "3"), ("--label", "a b"), ("--budget-us", "15000"), ("--rounds",),
                    ("--rounds", "6")):
            done = subprocess.run([self.tool, "--root", self.root, *bad], capture_output=True, text=True)
            self.assertEqual(done.returncode, 2, bad)
        self.assertEqual(self.get(CPU + "scaling_setspeed"), "<unsupported>")

    def test_as_built_for_a_unit(self):
        """Nothing renamed, this computer's own clock: two seconds a window, and back."""
        done, run = self.run_tool("--seconds", "2", "--settle", "1", "--arms", "frame,rest", tool=self.plain)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((run["ended"], run["restored"]), ("ok", True))
        self.assertEqual([w["arm"] for w in run["windows"]], ["frame", "rest", "rest", "frame"])
        self.assertEqual(self.get(CPU + "scaling_setspeed"), "1416000")
        self.as_found()


if __name__ == "__main__":
    unittest.main()
