/* Shared host and minimal QEMU PID 1 test table. */
static const char *const common_env[] = { "PATH=/usr/bin:/bin", "T=" TROOT, NULL };
static const struct { const char *what, *where, *type, *opts; unsigned long flags; } mounts[] = { { 0 } };
static const struct { const char *path; mode_t mode; unsigned uid, gid; } directories[] = {
    { "/run", 0755 }, { "/run/bird", 0755 }, { "/run/bird/log", 0750 },
    { "/sys", 0755 }, { "/sys/fs", 0755 }, { "/sys/fs/cgroup", 0755 },
    { "/run/bird/mask", 0755 }, { "/run/bird/mask/masked", 0755 }, { "/storage", 0755 }, { "/storage/.cache", 0755 },
};
static const struct { const char *path; unsigned major, minor; mode_t mode; } nodes[] = { { "/dev/uhid", 10, 239, 0600 } };
static const struct { const char *path, *target; } links[] = { { "/var-run", "run" } };
static const struct { const char *file, *value; } sysctls[] = { { 0 } };
static const struct { const char *where, *options; } overlays[] = { { 0 } };
#define ARGV(...) ((const char *const[]){ __VA_ARGS__, NULL })
#define SH(cmd) ARGV("/bin/sh", "-c", cmd)
#ifdef BIRD_INIT_GUEST
/* Early BusyBox has neither touch nor fractional sleep; the guest
 * controls bus readiness explicitly instead of racing a short timer. */
#define MARK(name) ": >$T/" name
#define ORDER_DELAY "sleep 1"
#define BUS_DELAY "while [ ! -e $T/bus-release ]; do sleep 1; done"
#define BUS_READY TROOT "/bus-ready"
#define POST_MARK MARK("post") "; grep -F 'stubborn did not stop, killing' /run/bird/log/init >/dev/console && echo BIRD_GUEST_STOP_POST=ok >/dev/console"
#else
#define MARK(name) "touch $T/" name
#define ORDER_DELAY "sleep 0.2"
#define BUS_DELAY "sleep 0.3"
#define BUS_READY "/bus-ready"
#define POST_MARK MARK("post")
#define BIRD_DBUS_SEND TROOT "/dbus-send"
#endif
static const struct service services[] = {
    /* Ordering: b waits for a to finish, c only for b to start. */
    { .name = "a", .kind = ONESHOT, .argv = SH(ORDER_DELAY "; echo a >>$T/order") },
    { .name = "b", .kind = SIMPLE, .after = "a", .argv = SH("echo b >>$T/order; exec sleep 100") },
    { .name = "c", .kind = ONESHOT, .after = "b", .argv = SH("echo c >>$T/order") },
    /* Fails twice, then succeeds: restarted on failure only. */
    { .name = "flaky", .kind = SIMPLE, .restart = ON_FAILURE, .restart_ms = 50,
      .argv = SH("echo x >>$T/flaky; [ $(wc -l <$T/flaky) -ge 3 ] && exec sleep 100; exit 1") },
#ifndef BIRD_INIT_GUEST
    /* Dies once. It starts again only after its clean-up, which may hang. */
    { .name = "crashy", .kind = SIMPLE, .restart = ON_FAILURE, .restart_ms = 50,
      .post = SH("[ ! -e $T/hang-post ] || exec sleep 100; sleep 0.3; " MARK("cleaned")),
      .argv = SH("echo x >>$T/crashy; [ $(wc -l <$T/crashy) -ge 2 ] || exit 1; "
                 "[ -e $T/cleaned ] || " MARK("too-early") "; exec sleep 100") },
#endif
#ifndef BIRD_INIT_GUEST
    /* Dies five times at once, then once after it stayed up a while, then stays. */
    { .name = "backs-off", .kind = SIMPLE, .restart = ON_FAILURE, .restart_ms = 100, .restart_backs_off = true,
      .argv = SH("date +%s%N >>$T/backs-off; n=$(wc -l <$T/backs-off); [ $n -ge 6 ] || exit 1; "
                 "[ $n -ge 7 ] || { sleep 1.5; date +%s%N >$T/settled; exit 1; }; exec sleep 100") },
    /* Ends well on TERM, as the menu's supervisor does. Only a stop is final. */
    { .name = "stays", .kind = SIMPLE, .restart = ALWAYS, .restart_ms = 50,
      .argv = SH("trap 'exit 0' TERM; echo $$ >>$T/stays; while :; do sleep 0.05; done") },
    /* Slow to end and slow to clean up. Two at once, or a start before the clean-up, leaves "two". */
    { .name = "single", .kind = SIMPLE, .post = SH("sleep 0.3; rmdir $T/single-here"),
      .argv = SH("mkdir $T/single-here || " MARK("two") "; trap 'sleep 0.3; exit 0' TERM; "
                 "echo x >>$T/single; while :; do sleep 0.05; done") },
#endif
    { .name = "broken", .kind = ONESHOT, .argv = SH("exit 3") },
    { .name = "needs-broken", .kind = ONESHOT, .requires = "broken", .argv = SH(MARK("ran-needs")) },
    { .name = "skip", .kind = ONESHOT, .if_exists = "/no/such", .argv = SH(MARK("ran-skip")) },
    { .name = "masked", .kind = ONESHOT, .argv = SH(MARK("ran-masked")) },
    { .name = "stale", .kind = SIMPLE, .on_demand = true, .ready_path = "/stale-ready",
      .argv = SH("[ ! -e " TROOT "/stale-ready ] || touch " TROOT "/saw-stale; touch " TROOT "/stale-ran; exec sleep 100") },
    { .name = "demand", .kind = SIMPLE, .on_demand = true, .argv = SH(MARK("demand") "; exec sleep 100") },
    /* A request for a service still waiting on its order starts it only
     * after that order is met. */
    { .name = "slow", .kind = ONESHOT, .argv = SH("sleep 3; " MARK("slow")) },
    { .name = "after-slow", .kind = ONESHOT, .on_demand = true, .after = "slow",
      .argv = SH("[ -e $T/slow ] && " MARK("after-slow")) },
    /* An on-demand bus: ordering after it alone does not wait for it or
     * start it; requiring it starts it first, also after a stop. */
    { .name = "bus", .kind = SIMPLE, .on_demand = true, .ready_path = BUS_READY,
      .argv = SH("echo bus >>$T/bus; " BUS_DELAY "; " MARK("bus-ready") "; exec sleep 100") },
    { .name = "after-bus", .kind = ONESHOT, .after = "bus", .argv = SH(MARK("after-bus")) },
    { .name = "needs-bus", .kind = SIMPLE, .on_demand = true, .after = "bus", .requires = "bus",
      .argv = SH("[ -e $T/bus-ready ] && exec sleep 100") },
#ifndef BIRD_INIT_GUEST
    /* A counter that goes up later, one that was up already, one this kernel lacks. */
    { .name = "counter", .kind = ONESHOT, .on_demand = true, .after = "slow", .counts = "/counter",
      .argv = SH("[ -e $T/slow ] && echo x >>$T/counter-ran") },
    { .name = "counted", .kind = ONESHOT, .on_demand = true, .after = "a", .counts = "/counted",
      .argv = SH("echo x >>$T/counted-ran") },
    { .name = "no-counter", .kind = ONESHOT, .on_demand = true, .counts = "/no-counter", .argv = SH(MARK("no-counter-ran")) },
    /* Never ends. The next one waits for it 0.4 s, and it is left running. */
    { .name = "hangs", .kind = ONESHOT, .wait_ms = 400, .argv = SH("exec sleep 100") },
    { .name = "after-hangs", .kind = ONESHOT, .after = "hangs", .argv = SH(MARK("after-hangs")) },
    /* Ends after its limit. */
    { .name = "late", .kind = ONESHOT, .wait_ms = 200, .argv = SH("sleep 1") },
    { .name = "after-late", .kind = ONESHOT, .after = "late", .argv = SH("echo x >>$T/after-late") },
    /* Ends in time: its limit starts nothing twice. */
    { .name = "in-time", .kind = ONESHOT, .wait_ms = 400, .argv = SH("sleep 0.1") },
    { .name = "after-in-time", .kind = ONESHOT, .after = "in-time", .argv = SH("echo x >>$T/after-in-time") },
    /* Up once its name is on the bus, asked through a fake dbus-send. */
    { .name = "named", .kind = SIMPLE, .on_demand = true, .ready_bus = "test.named",
      .argv = SH("sleep 0.3; " MARK("name-test.named") "; exec sleep 100") },
    { .name = "needs-named", .kind = ONESHOT, .on_demand = true, .after = "named", .requires = "named",
      .argv = SH("[ -e $T/name-test.named ] && " MARK("needs-named")) },
#endif
    /* Ignores TERM: killed at its deadline. Stopped first, so its post runs. */
    { .name = "stubborn", .kind = SIMPLE, .stop_ms = 300, .post = SH(POST_MARK),
      .argv = SH("trap '' TERM; echo s >>$T/order2; while :; do sleep 1; done") },
};
