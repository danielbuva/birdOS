/* Linux foreground scope operations. The manager's invocation object
 * expires with one run of a unit, even when the name is reused. */
#define _GNU_SOURCE
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/pidfd.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <systemd/sd-bus.h>
#include <systemd/sd-id128.h>

#define SERVICE "org.freedesktop.systemd1"
#define MANAGER SERVICE ".Manager"
#define UNIT SERVICE ".Unit"
#define NO_INVOCATION SERVICE ".NoUnitForInvocationID"
#define ROOT "/org/freedesktop/systemd1"
#define SECOND 1000000

enum result { ACTIVE, GONE, UNKNOWN };

struct scope {
    sd_bus *bus;
    const char *name;
    char *path;
    sd_id128_t id;
    bool notified;
    const char *job;
    bool started;
};

static bool scope_name(const char *s)
{
    const char prefix[] = "bird-content-";
    size_t n = sizeof(prefix) - 1;
    if (strncmp(s, prefix, n))
        return false;
    s += n;
    if (strspn(s, "0123456789abcdef") != 8 || s[8] != '-')
        return false;
    s += 9;
    n = strspn(s, "0123456789");
    if (!n || n > 10 || s[n] != '-')
        return false;
    s += n + 1;
    n = strspn(s, "0123456789");
    return n && n <= 12 && !strcmp(s + n, ".scope");
}

static int64_t now_us(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t) < 0)
        return -1;
    return (int64_t)t.tv_sec * SECOND + t.tv_nsec / 1000;
}

static int notified(sd_bus_message *message, void *data, sd_bus_error *error)
{
    struct scope *s = data;
    const char *name;
    (void)error;
    if (s->job) {
        const char *path, *outcome;
        uint32_t id;
        if (sd_bus_message_read(message, "uoss", &id, &path, &name, &outcome) == 1 &&
            !strcmp(path, s->job) && !strcmp(s->name, name)) {
            s->notified = true;
            s->started = !strcmp(outcome, "done");
        }
        return 0;
    }
    if (sd_bus_message_read(message, "s", &name) == 1 && !strcmp(s->name, name))
        s->notified = true;
    return 0;
}

static bool subscribe(struct scope *s, const char *event)
{
    return sd_bus_match_signal(s->bus, NULL, SERVICE, ROOT, MANAGER, event, notified, s) >= 0 &&
           sd_bus_call_method(s->bus, SERVICE, ROOT, MANAGER, "Subscribe", NULL, NULL, "") >= 0;
}

/* A signal is only a hint. Keep one deadline across unrelated wakes
 * and always query the manager again, including after lost signals. */
static bool wait_change(struct scope *s, int64_t until)
{
    for (;;) {
        int64_t now = now_us();
        if (now < 0)
            return false;
        if (s->notified || now >= until) {
            s->notified = false;
            return true;
        }
        int r = sd_bus_process(s->bus, NULL);
        if (r < 0 || (!r && sd_bus_wait(s->bus, until - now) < 0))
            return false;
    }
}

/* A missing invocation is the only negative manager lookup which
 * proves disappearance. Never send a signal via a reusable unit name. */
static int lookup(struct scope *s)
{
    sd_bus_message *request = NULL, *reply = NULL;
    sd_bus_error error = SD_BUS_ERROR_NULL;
    const char *path;
    int result = UNKNOWN;
    if (sd_bus_message_new_method_call(s->bus, &request, SERVICE, ROOT, MANAGER,
                                      "GetUnitByInvocationID") >= 0 &&
        sd_bus_message_append_array(request, 'y', s->id.bytes, sizeof(s->id.bytes)) >= 0 &&
        sd_bus_call(s->bus, request, 0, &error, &reply) >= 0 &&
        sd_bus_message_read(reply, "o", &path) == 1 && !strcmp(path, s->path))
        result = ACTIVE;
    else if (sd_bus_error_has_name(&error, NO_INVOCATION))
        result = GONE;
    sd_bus_error_free(&error);
    sd_bus_message_unref(reply);
    sd_bus_message_unref(request);
    return result;
}

static int inspect(struct scope *s, int sig)
{
    char *name = NULL, *load = NULL, *state = NULL;
    int result = lookup(s);
    if (result != ACTIVE)
        return result;
    result = UNKNOWN;
    if (sd_bus_get_property_string(s->bus, SERVICE, s->path, UNIT, "Id", NULL, &name) < 0 ||
        strcmp(name, s->name) ||
        sd_bus_get_property_string(s->bus, SERVICE, s->path, UNIT, "LoadState", NULL, &load) < 0 ||
        strcmp(load, "loaded") ||
        sd_bus_get_property_string(s->bus, SERVICE, s->path, UNIT, "ActiveState", NULL, &state) < 0)
        goto out;
    if (!strcmp(state, "inactive")) {
        result = GONE;
        goto out;
    }
    if (strcmp(state, "active") && strcmp(state, "activating") &&
        strcmp(state, "deactivating") && strcmp(state, "reloading"))
        goto out;
    if (sig) {
        if (sd_bus_call_method(s->bus, SERVICE, s->path, UNIT, "Kill", NULL, NULL,
                               "si", "all", sig) < 0)
            goto out;
        printf("content_scope=%s invocation=" SD_ID128_FORMAT_STR " action=%s\n",
               s->name, SD_ID128_FORMAT_VAL(s->id), sig == SIGTERM ? "term" : "kill");
        fflush(stdout);
    }
    result = ACTIVE;
out:
    free(state);
    free(load);
    free(name);
    if (result == UNKNOWN && lookup(s) == GONE)
        result = GONE;
    return result;
}

static int wait_scope(struct scope *s, int64_t duration)
{
    int64_t start = now_us();
    if (start < 0)
        return UNKNOWN;
    for (;;) {
        int64_t now = now_us(), until = start + duration;
        if (now < start)
            return UNKNOWN;
        if (now >= until)
            return inspect(s, 0);
        if (until - now > SECOND / 4)
            until = now + SECOND / 4;
        if (!wait_change(s, until))
            return UNKNOWN;
        int result = inspect(s, 0);
        if (result != ACTIVE)
            return result;
    }
}

static int complete(struct scope *s, bool stop)
{
    /* Usually the root process was last and the unit is already gone.
     * Subscribe before signaling, or recheck after subscribing. */
    int result;
    if (!stop && (result = inspect(s, 0)) != ACTIVE)
        return result;
    if (!subscribe(s, "UnitRemoved"))
        return UNKNOWN;
    result = inspect(s, stop ? SIGTERM : 0);
    if (result != ACTIVE)
        return result;
    if (!stop)
        return wait_scope(s, SECOND);
    /* Grace starts only after TERM was delivered. Never escalate an
     * uncertain observation, failed clock or missing invocation. */
    result = wait_scope(s, 4 * SECOND + 10000);
    if (result != ACTIVE)
        return result;
    result = inspect(s, SIGKILL);
    if (result != ACTIVE)
        return result;
    return wait_scope(s, SECOND);
}

/* Only the gated process can report its own identity. A scope
 * name or a queued job by itself is insufficient authority to exec. */
static int registration(struct scope *s, int fd)
{
    sd_bus_message *reply = NULL;
    const char *unit, *path;
    const void *bytes;
    size_t length;
    char *group = NULL;
    char hex[SD_ID128_STRING_MAX];
    int result = UNKNOWN;
    if (sd_bus_call_method(s->bus, SERVICE, ROOT, MANAGER, "GetUnitByPIDFD",
                           NULL, &reply, "h", fd) < 0 ||
        sd_bus_message_read(reply, "os", &path, &unit) != 1)
        goto out;
    if (strcmp(unit, s->name) ||
        sd_bus_message_read_array(reply, 'y', &bytes, &length) <= 0 ||
        length != sizeof(s->id.bytes))
        goto out;
    memcpy(s->id.bytes, bytes, length);
    if (sd_id128_is_null(s->id) ||
        sd_bus_path_encode(ROOT "/unit", sd_id128_to_string(s->id, hex), &s->path) < 0 ||
        sd_bus_get_property_string(s->bus, SERVICE, s->path, SERVICE ".Scope",
                                   "ControlGroup", NULL, &group) < 0 ||
        strncmp(group, "/system.slice/", sizeof("/system.slice/") - 1) ||
        strcmp(group + sizeof("/system.slice/") - 1, s->name))
        goto out;
    if (!setenv("INVOCATION_ID", hex, 1) &&
        dprintf(3, "%s %s\n", hex, group) > 0)
        result = ACTIVE;
out:
    free(group);
    sd_bus_message_unref(reply);
    return result;
}

/* The runner holds both channels open. Its death before either
 * authorization cannot release a child, even before the guard starts. */
static bool permission(char expected)
{
    struct pollfd p = { .fd = 4, .events = POLLIN };
    char byte;
    return poll(&p, 1, 5000) == 1 && (p.revents & POLLIN) &&
           read(4, &byte, 1) == 1 && byte == expected;
}

static bool handshake(void)
{
    struct stat reply, gate;
    return !fstat(3, &reply) && S_ISFIFO(reply.st_mode) &&
           !fstat(4, &gate) && S_ISFIFO(gate.st_mode) &&
           reply.st_ino != gate.st_ino && write(3, "ready\n", 6) == 6 &&
           permission('G');
}

/* Only start after the runner has published its crash lease. Bind this
 * process by pidfd. A queued job, ambiguous reply or reused name must
 * never authorize exec. Keep the environment, cwd, log and direct PID. */
static int launch(struct scope *s)
{
    sd_bus_message *reply = NULL;
    int result = UNKNOWN;
    int fd = pidfd_open(getpid(), 0);
    if (fd < 0)
        return UNKNOWN;
    if (!subscribe(s, "JobRemoved") ||
        sd_bus_call_method(s->bus, SERVICE, ROOT, MANAGER, "StartTransientUnit",
                           NULL, &reply, "ssa(sv)a(sa(sv))", s->name, "fail", 4,
                           "Description", "s", "birdOS foreground content",
                           "CollectMode", "s", "inactive-or-failed",
                           "AddRef", "b", 1, "PIDFDs", "ah", 1, fd, 0) < 0 ||
        sd_bus_message_read(reply, "o", &s->job) != 1)
        goto out;
    int64_t start = now_us();
    if (start >= 0 && wait_change(s, start + 3 * SECOND) && s->started)
        result = registration(s, fd);
out:
    sd_bus_message_unref(reply);
    close(fd);
    return result;
}

int main(int argc, char **argv)
{
    struct scope s = {0};
    int result = UNKNOWN;
    bool run = argc >= 4 && !strcmp(argv[1], "launch");
    if ((!run && argc != 4) || !scope_name(argv[2]))
        return UNKNOWN;
    s.name = argv[2];
    if (run && !handshake())
        return 125;
    if (sd_bus_open_system(&s.bus) < 0 || sd_bus_set_method_call_timeout(s.bus, SECOND) < 0)
        goto out;
    if (run)
        result = launch(&s);
    else if (strlen(argv[3]) == 32 && strspn(argv[3], "0123456789abcdef") == 32 &&
             sd_id128_from_string(argv[3], &s.id) >= 0 && !sd_id128_is_null(s.id) &&
             sd_bus_path_encode(ROOT "/unit", argv[3], &s.path) >= 0) {
        if (!strcmp(argv[1], "active"))
            result = inspect(&s, 0);
        else if (!strcmp(argv[1], "wait"))
            result = complete(&s, false);
        else if (!strcmp(argv[1], "stop"))
            result = complete(&s, true);
    }
out:
    sd_bus_flush_close_unref(s.bus);
    free(s.path);
    if (run) {
        if (result != ACTIVE) {
            (void)!write(3, "failed\n", 7);
            return 125;
        }
        /* Releasing the control lock and executing the provider both
         * require the runner to have published the exact invocation. */
        if (close(3) < 0 || !permission('A') || close(4) < 0)
            return 125;
        execvp(argv[3], argv + 3);
        perror(argv[3]);
        return 1;
    }
    return result;
}
