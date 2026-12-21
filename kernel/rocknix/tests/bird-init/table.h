/* Test table for test-bird-init.py. Runs outside PID 1 under BIRD_INIT_ROOT. */
static const char *const common_env[] = { "PATH=/usr/bin:/bin", "T=" TROOT, NULL };
static const struct { const char *what, *where, *type, *opts; unsigned long flags; } mounts[] = { { 0 } };
static const struct { const char *path; mode_t mode; } directories[] = {
    { "/run", 0755 }, { "/run/bird", 0755 }, { "/run/bird/log", 0750 },
    { "/sys", 0755 }, { "/sys/fs", 0755 }, { "/sys/fs/cgroup", 0755 },
    { "/run/bird/mask", 0755 }, { "/run/bird/mask/masked", 0755 }, { "/storage", 0755 }, { "/storage/.cache", 0755 },
};
static const struct { const char *path, *target; } links[] = { { "/var-run", "run" } };
static const struct { const char *file, *value; } sysctls[] = { { 0 } };
#define ARGV(...) ((const char *const[]){ __VA_ARGS__, NULL })
#define SH(cmd) ARGV("/bin/sh", "-c", cmd)
static const struct service services[] = {
    /* Ordering: b waits for a to finish, c only for b to start. */
    { .name = "a", .kind = ONESHOT, .argv = SH("sleep 0.2; echo a >>$T/order") },
    { .name = "b", .kind = SIMPLE, .after = "a", .argv = SH("echo b >>$T/order; exec sleep 100") },
    { .name = "c", .kind = ONESHOT, .after = "b", .argv = SH("echo c >>$T/order") },
    /* Fails twice, then succeeds: restarted on failure only. */
    { .name = "flaky", .kind = SIMPLE, .restart = ON_FAILURE, .restart_ms = 50,
      .argv = SH("echo x >>$T/flaky; [ $(wc -l <$T/flaky) -ge 3 ] && exec sleep 100; exit 1") },
    { .name = "broken", .kind = ONESHOT, .argv = SH("exit 3") },
    { .name = "needs-broken", .kind = ONESHOT, .requires = "broken", .argv = SH("touch $T/ran-needs") },
    { .name = "skip", .kind = ONESHOT, .if_exists = "/no/such", .argv = SH("touch $T/ran-skip") },
    { .name = "masked", .kind = ONESHOT, .argv = SH("touch $T/ran-masked") },
    { .name = "demand", .kind = SIMPLE, .on_demand = true, .argv = SH("touch $T/demand; exec sleep 100") },
    /* A request for a service still waiting on its order starts it only
     * after that order is met. */
    { .name = "slow", .kind = ONESHOT, .argv = SH("sleep 3; touch $T/slow") },
    { .name = "after-slow", .kind = ONESHOT, .on_demand = true, .after = "slow",
      .argv = SH("[ -e $T/slow ] && touch $T/after-slow") },
    /* An on-demand bus: ordering after it alone does not wait for it or
     * start it; requiring it starts it first, also after a stop. */
    { .name = "bus", .kind = SIMPLE, .on_demand = true, .ready_path = "/bus-ready",
      .argv = SH("echo bus >>$T/bus; sleep 0.3; touch $T/bus-ready; exec sleep 100") },
    { .name = "after-bus", .kind = ONESHOT, .after = "bus", .argv = SH("touch $T/after-bus") },
    { .name = "needs-bus", .kind = SIMPLE, .on_demand = true, .after = "bus", .requires = "bus",
      .argv = SH("[ -e $T/bus-ready ] && exec sleep 100") },
    /* Ignores TERM: killed at its deadline. Stopped first, so its post runs. */
    { .name = "stubborn", .kind = SIMPLE, .stop_ms = 300, .post = SH("touch $T/post"),
      .argv = SH("trap '' TERM; echo s >>$T/order2; while :; do sleep 1; done") },
};
