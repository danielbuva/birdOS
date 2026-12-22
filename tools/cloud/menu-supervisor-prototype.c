/* Host experiment only, never installed. Exercise the menu wait/dispatch
 * nucleus on explicit fixture children/files. All actions are names printed
 * to stdout, never applied to a system. Resource ownership, early adoption,
 * power and services remain with the existing supervisor and bird-scope. */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static const char *action(int n)
{
    static const char *const names[] = {
        "content", "poweroff", "portmaster", "reload", "reboot", "tester",
        "battery", "update", "bluetooth", "import", "problem", "wifi"
    };
    return n >= 10 && n <= 21 ? names[n - 10] : "stop";
}

/* HOST fixture: exact two digit line, consume before emitting. Do not add
 * file or device authorities beyond the supplied disposable test path. */
static int handoff(const char *path)
{
    unsigned char row[4];
    size_t used = 0;
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return errno == ENOENT ? 0 : 1;
    while (used < sizeof(row)) {
        ssize_t n = read(fd, row + used, sizeof(row) - used);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { close(fd); return 1; }
        if (!n) break;
        used += (size_t)n;
    }
    if (close(fd)) return 1;
    if (unlink(path)) return 1;
    if (used != 3 || row[2] != '\n' || row[0] < '0' || row[0] > '9' ||
        row[1] < '0' || row[1] > '9') return 0;
    int n = (row[0] - '0') * 10 + row[1] - '0';
    /* Early reload consumes the request without launching anything. */
    if (n >= 10 && n <= 21 && n != 13) puts(action(n));
    return 0;
}

static int gone(pid_t pid)
{
    siginfo_t si;
    memset(&si, 0, sizeof(si));
    if (waitid(P_PID, (id_t)pid, &si, WEXITED | WNOHANG | WNOWAIT))
        return errno == EINTR ? 0 : -1;
    return si.si_pid != 0;
}

static void pause20(void)
{
    struct timespec t = { .tv_nsec = 20000000 };
    while (nanosleep(&t, &t) && errno == EINTR) {}
}

static int reap(pid_t pid)
{
    int status;
    pid_t result;
    do { result = waitpid(pid, &status, 0); } while (result < 0 && errno == EINTR);
    if (result != pid) return 1;
    return WIFEXITED(status) ? WEXITSTATUS(status) :
           WIFSIGNALED(status) ? 128 + WTERMSIG(status) : 1;
}

static int fixture_wait_once(char **args)
{
    const char *marker = args[1];
    if (unlink(marker) && errno != ENOENT) return 1;
    pid_t pid = fork();
    if (pid < 0) return 1;
    if (!pid) { execv(args[0], args); _exit(127); }
    bool ready = false;
    for (unsigned i = 0; i < 1000; ++i) {
        if (gone(pid)) break;
        if (!access(marker, F_OK)) {
            if (!gone(pid)) ready = true;
            break;
        }
        pause20();
    }
    if (!ready) {
        /* Only our unreaped fixture child; never an adopted or arbitrary PID. */
        if (!gone(pid)) {
            kill(pid, SIGTERM);
            for (unsigned i = 0; i < 50 && !gone(pid); ++i) pause20();
            if (!gone(pid)) kill(pid, SIGKILL);
        }
        int result = reap(pid);
        printf("startup-result %d\n", result);
        puts("startup-failure");
        return 1;
    }
    puts("ready");
    fflush(stdout);
    /* Child exit wakes the kernel-owned blocking wait; no steady idle scan. */
    const char *name = action(reap(pid));
    puts(name);
    fflush(stdout);
    return !strcmp(name, "stop");
}

static int fixture_wait(char **args, bool loop)
{
    do {
        if (fixture_wait_once(args)) return 1;
    } while (loop);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 3 && !strcmp(argv[1], "--handoff-fixture")) return handoff(argv[2]);
    if (argc == 3 && !strcmp(argv[1], "--exit-fixture")) {
        char *end;
        long n = strtol(argv[2], &end, 10);
        if (!*argv[2] || *end || n < 0 || n > 255) return 2;
        const char *name = action((int)n);
        puts(name);
        return !strcmp(name, "stop");
    }
    if (argc == 6 && !strcmp(argv[1], "--wait-fixture")) return fixture_wait(argv + 2, false);
    if (argc == 6 && !strcmp(argv[1], "--loop-fixture")) return fixture_wait(argv + 2, true);
    fputs("host fixture only: --exit-fixture CODE | --handoff-fixture FILE | --wait-fixture CHILD MARKER FIFO MODE | --loop-fixture CHILD MARKER FIFO MODE\n", stderr);
    return 2;
}
