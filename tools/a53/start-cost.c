// Lab only. What one start of a program costs: time from the request to its
// exit, core time, page faults, and the files its loader opened and mapped.
//
//   start-cost --arm NAME [-n 30] [--gap MS] -- PROGRAM ARG...
//
// Give it something that starts and leaves at once: "/usr/bin/true",
// "/usr/bin/bash -c :", "/usr/bin/retroarch --version". Run it on both builds
// with the menu idle, alternating where one build holds both programs.
// Prints one JSON line. start_cost.py compares them.
// It changes no setting and no core mask. Never put it in SYSTEM.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ptrace.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define MAX_RUNS 1000

struct run { double wall, cpu, minor, major; };

static double now_us(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC_RAW, &t);
    return t.tv_sec * 1e6 + t.tv_nsec / 1e3;
}

static pid_t start(char **argv, int traced)
{
    pid_t pid = vfork();
    if (!pid) {
        /* Its output belongs to no measurement. */
        int null = open("/dev/null", O_RDWR | O_CLOEXEC);
        if (null < 0 || dup2(null, 0) < 0 || dup2(null, 1) < 0 || dup2(null, 2) < 0 ||
            (traced && ptrace(PTRACE_TRACEME, 0, 0, 0)))
            _exit(126);
        execv(argv[0], argv);
        _exit(127);
    }
    return pid;
}

static int run(char **argv, struct run *r)
{
    struct rusage u;
    int status;
    double begin = now_us();
    pid_t pid = start(argv, 0);
    if (pid < 0 || wait4(pid, &status, 0, &u) != pid)
        return -1;
    r->wall = now_us() - begin;
    r->cpu = (u.ru_utime.tv_sec + u.ru_stime.tv_sec) * 1e6 + u.ru_utime.tv_usec + u.ru_stime.tv_usec;
    r->minor = u.ru_minflt;
    r->major = u.ru_majflt;
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

/* Stop the program as it leaves and count the files still mapped. The
 * loader's own libraries stay mapped until then. */
static int mapped(char **argv)
{
    int status, files = 0;
    pid_t pid = start(argv, 1);
    if (pid < 0 || waitpid(pid, &status, 0) != pid || !WIFSTOPPED(status))
        return -1;
    if (ptrace(PTRACE_SETOPTIONS, pid, 0, PTRACE_O_TRACEEXIT | PTRACE_O_EXITKILL)) {
        kill(pid, SIGKILL);
        waitpid(pid, &status, 0);
        return -1;
    }
    for (int signal = 0;;) {
        if (ptrace(PTRACE_CONT, pid, 0, signal) || waitpid(pid, &status, __WALL) != pid || !WIFSTOPPED(status))
            return -1;
        if (status >> 8 == (SIGTRAP | PTRACE_EVENT_EXIT << 8))
            break;
        signal = WSTOPSIG(status) == SIGTRAP ? 0 : WSTOPSIG(status);
    }
    char path[40], line[4400], last[4400] = "";
    snprintf(path, sizeof(path), "/proc/%d/maps", pid);
    FILE *f = fopen(path, "re");
    while (f && fgets(line, sizeof(line), f)) {
        char *name = strchr(line, '/');
        if (name && strcmp(name, last)) {
            files++;
            strcpy(last, name);
        }
    }
    if (f)
        fclose(f);
    /* It is already leaving, where SIGKILL no longer wakes it. */
    ptrace(PTRACE_DETACH, pid, 0, 0);
    waitpid(pid, &status, 0);
    return files ? files : -1;
}

static int order(const void *a, const void *b)
{
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

static void quoted(const char *s)
{
    putchar('"');
    for (; *s; s++)
        if (*s == '"' || *s == '\\')
            printf("\\%c", *s);
        else if ((unsigned char)*s < 32)
            printf("\\u%04x", *s);
        else
            putchar(*s);
    putchar('"');
}

static void field(const char *name, const struct run *runs, int n, size_t offset)
{
    double v[MAX_RUNS];
    for (int i = 0; i < n; i++)
        v[i] = *(const double *)((const char *)&runs[i] + offset);
    qsort(v, n, sizeof(*v), order);
    printf(",\"%s\":{\"min\":%.0f,\"p50\":%.0f,\"p90\":%.0f}", name, v[0], v[n / 2], v[n * 9 / 10]);
}

int main(int argc, char **argv)
{
    static struct run runs[MAX_RUNS];
    const char *arm = "";
    int n = 30, gap = 20, i = 1, code = 0;
    for (; i < argc && strcmp(argv[i], "--"); i += 2) {
        if (i + 1 >= argc)
            goto usage;
        if (!strcmp(argv[i], "--arm"))
            arm = argv[i + 1];
        else if (!strcmp(argv[i], "-n"))
            n = atoi(argv[i + 1]);
        else if (!strcmp(argv[i], "--gap"))
            gap = atoi(argv[i + 1]);
        else
            goto usage;
    }
    char **program = argv + i + 1;
    if (i + 1 >= argc || program[0][0] != '/' || !*arm || n < 1 || n > MAX_RUNS || gap < 0 || gap > 10000)
        goto usage;
    struct run first;
    if ((code = run(program, &first)) < 0 || code >= 126) {
        fprintf(stderr, "start-cost: cannot start %s (%d)\n", program[0], code);
        return 1;
    }
    struct timespec pause = { gap / 1000, gap % 1000 * 1000000L };
    for (int k = 0; k < n; k++) {
        nanosleep(&pause, NULL);
        if (run(program, &runs[k]) != code) {
            fprintf(stderr, "start-cost: the exit status changed\n");
            return 1;
        }
    }
    printf("{\"arm\":");
    quoted(arm);
    printf(",\"command\":[");
    for (char **p = program; *p; p++) {
        if (p != program)
            putchar(',');
        quoted(*p);
    }
    printf("],\"n\":%d,\"exit\":%d,\"files\":%d,\"first_us\":%.0f,\"first_major\":%.0f",
           n, code, mapped(program), first.wall, first.major);
    field("wall_us", runs, n, offsetof(struct run, wall));
    field("cpu_us", runs, n, offsetof(struct run, cpu));
    field("minor", runs, n, offsetof(struct run, minor));
    puts("}");
    return 0;
usage:
    fprintf(stderr, "usage: start-cost --arm NAME [-n RUNS] [--gap MS] -- /PROGRAM ARG...\n");
    return 2;
}
