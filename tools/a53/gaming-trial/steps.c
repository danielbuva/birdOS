// Lab only. Lists what the programs behind one game start do, with times: programs started,
// files opened, waits, the graphics driver's calls. Follows PID and all it starts from now on.
// Every call it sees costs two stops, so compare the total with a start without it.
//
//   steps PID SECONDS > list      (static: cc -O2 -static steps.c -o steps)
//
// A line: ms since the first program started, thread, its name, call, result, how long it took,
// and for a new program or the first pictures the page faults and processor time so far.
#define _GNU_SOURCE
#include <errno.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ptrace.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <linux/ptrace.h>

enum { THREADS = 512, LINES = 400000, TEXT = 88 };
struct thread { pid_t id; int in; long nr; uint64_t arg[6]; double since; char text[TEXT]; };
struct line { double at, took; long nr, result; uint64_t arg[6]; pid_t id; char name[16], text[TEXT], cost[48]; };
static struct thread threads[THREADS];
static struct line *lines;
static int used;
static volatile sig_atomic_t late;

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void stop(int signal) { (void)signal; late = 1; }

static struct thread *find(pid_t id) {
    struct thread *empty = NULL;
    for (int i = 0; i < THREADS; i++) {
        if (threads[i].id == id) return &threads[i];
        if (!threads[i].id && !empty) empty = &threads[i];
    }
    if (!empty) { fputs("steps: too many threads\n", stderr); exit(1); }
    memset(empty, 0, sizeof(*empty));
    empty->id = id;
    return empty;
}

static void text_at(pid_t id, uint64_t from, char *to, int space) {
    // One page at most in each read, because the next page may not exist.
    int done = 0;
    while (done < space - 1) {
        size_t part = 4096 - (from + done) % 4096;
        if (part > (size_t)(space - 1 - done)) part = space - 1 - done;
        struct iovec mine = { to + done, part }, theirs = { (void *)(uintptr_t)(from + done), part };
        ssize_t got = process_vm_readv(id, &mine, 1, &theirs, 1, 0);
        if (got <= 0) break;
        if (memchr(to + done, 0, got)) return;
        done += got;
    }
    to[done] = 0;
}

static int slurp(const char *path, char *to, int space) {
    FILE *f = fopen(path, "r");
    int got = f ? (int)fread(to, 1, space - 1, f) : 0;
    if (f) fclose(f);
    to[got > 0 ? got : 0] = 0;
    return got;
}

static void cost(pid_t id, char *to, int space) {
    char path[64], text[1024], *at;
    unsigned long small = 0, card = 0, user = 0, system = 0;
    snprintf(path, sizeof path, "/proc/%d/stat", id);
    slurp(path, text, sizeof text);
    if ((at = strrchr(text, ')')) && sscanf(at + 2, "%*c %*d %*d %*d %*d %*d %*u %lu %*u %lu %*u %lu %lu", &small, &card, &user, &system) == 4)
        snprintf(to, space, "faults %lu card %lu cpu %lu ms", small, card, (user + system) * 10);
}

static int has_path(long nr) {
    return nr == SYS_openat || nr == SYS_readlinkat || nr == SYS_faccessat || nr == SYS_newfstatat || nr == SYS_statx
        || nr == SYS_unlinkat || nr == SYS_mkdirat || nr == SYS_renameat2 ? 1 : nr == SYS_execve ? 0 : -1;
}

static const char *word(long nr) {
    static char other[24];
    switch (nr) {
#define NAME(x) case SYS_##x: return #x
    NAME(openat); NAME(readlinkat); NAME(faccessat); NAME(newfstatat); NAME(statx); NAME(unlinkat); NAME(mkdirat); NAME(renameat2);
    NAME(execve); NAME(read); NAME(pread64); NAME(write); NAME(mmap); NAME(munmap); NAME(mprotect); NAME(ioctl); NAME(futex); NAME(ppoll);
    NAME(pselect6); NAME(epoll_pwait); NAME(clone); NAME(wait4); NAME(waitid); NAME(connect); NAME(sendmsg); NAME(recvmsg); NAME(sendto);
    NAME(recvfrom); NAME(nanosleep); NAME(clock_nanosleep); NAME(close); NAME(getdents64); NAME(fsync); NAME(fdatasync); NAME(exit_group);
    NAME(exit); NAME(madvise); NAME(brk); NAME(lseek); NAME(fstat); NAME(rt_sigtimedwait); NAME(mount); NAME(umount2); NAME(sched_setaffinity);
    }
    snprintf(other, sizeof other, "call%ld", nr);
    return other;
}

static void entry(struct thread *t, struct ptrace_syscall_info *info) {
    t->in = 1; t->nr = info->entry.nr; t->since = now(); t->text[0] = 0;
    memcpy(t->arg, info->entry.args, sizeof(t->arg));
    int path = has_path(t->nr);
    if (path >= 0) text_at(t->id, t->arg[path], t->text, TEXT);
    if (t->nr == SYS_connect) {
        char address[110] = "";
        struct iovec mine = { address, sizeof address }, theirs = { (void *)(uintptr_t)t->arg[1], t->arg[2] < 110 ? t->arg[2] : 110 };
        if (process_vm_readv(t->id, &mine, 1, &theirs, 1, 0) > 2) snprintf(t->text, TEXT, "%.*s", TEXT - 1, address + 2 + !address[2]);
    }
}

static void leave(struct thread *t, long result) {
    if (!t->in) return;
    t->in = 0;
    if (used == LINES) return;
    struct line *l = &lines[used++];
    double end = now();
    *l = (struct line){ .at = t->since, .took = end - t->since, .nr = t->nr, .result = result, .id = t->id };
    memcpy(l->arg, t->arg, sizeof l->arg);
    memcpy(l->text, t->text, TEXT);
    char path[64];
    snprintf(path, sizeof path, "/proc/%d/comm", t->id);
    l->name[slurp(path, l->name, sizeof l->name) > 0 ? strcspn(l->name, "\n") : 0] = 0;
    // 0x64 is the graphics driver's letter: 0xb0 flips a picture, 0xbc sets the screen.
    int picture = t->nr == SYS_ioctl && (t->arg[1] >> 8 & 0xff) == 0x64 && ((t->arg[1] & 0xff) == 0xb0 || (t->arg[1] & 0xff) == 0xbc);
    if (t->nr == SYS_execve || picture || (t->nr == SYS_openat && strstr(t->text, "libretro.so"))) cost(t->id, l->cost, sizeof l->cost);
}

int main(int count, char **words) {
    if (count != 3) { fputs("use: steps PID SECONDS\n", stderr); return 2; }
    pid_t first = atoi(words[1]);
    long options = PTRACE_O_TRACESYSGOOD | PTRACE_O_TRACEFORK | PTRACE_O_TRACEVFORK | PTRACE_O_TRACECLONE | PTRACE_O_TRACEEXEC;
    lines = calloc(LINES, sizeof *lines);
    if (!lines || ptrace(PTRACE_SEIZE, first, 0, options)) { perror("steps"); return 1; }
    find(first);
    ptrace(PTRACE_INTERRUPT, first, 0, 0);
    struct sigaction act = { .sa_handler = stop };
    sigaction(SIGALRM, &act, NULL); sigaction(SIGINT, &act, NULL); sigaction(SIGTERM, &act, NULL);
    alarm(atoi(words[2]));
    int left = 1;
    while (left && !late) {
        int status;
        pid_t id = waitpid(-1, &status, __WALL);
        if (id < 0) { if (errno == EINTR) continue; break; }
        struct thread *t = find(id);
        if (WIFEXITED(status) || WIFSIGNALED(status)) { leave(t, status); t->id = 0; left = 0; for (int i = 0; i < THREADS; i++) left += threads[i].id != 0; continue; }
        int signal = WSTOPSIG(status), event = status >> 16;
        if (signal == (SIGTRAP | 0x80)) {
            struct ptrace_syscall_info info;
            if (ptrace(PTRACE_GET_SYSCALL_INFO, id, sizeof info, &info) > 0) {
                if (info.op == PTRACE_SYSCALL_INFO_ENTRY) entry(t, &info);
                else if (info.op == PTRACE_SYSCALL_INFO_EXIT) leave(t, info.exit.rval);
            }
            signal = 0;
        } else if (event == PTRACE_EVENT_STOP) {
            if (signal == SIGSTOP || signal == SIGTSTP || signal == SIGTTIN || signal == SIGTTOU) { ptrace(PTRACE_LISTEN, id, 0, 0); continue; }
            signal = 0;
        } else if (event) signal = 0;
        ptrace(PTRACE_SYSCALL, id, 0, signal);
    }
    // Let go of everyone: each thread has to stand still for that.
    for (int i = 0; i < THREADS; i++) if (threads[i].id) ptrace(PTRACE_INTERRUPT, threads[i].id, 0, 0);
    alarm(0);
    for (int i = 0; i < THREADS; i++) if (threads[i].id) {
        int status;
        for (int tries = 0; tries < 200; tries++) {
            pid_t id = waitpid(threads[i].id, &status, __WALL | WNOHANG);
            if (id == 0) { usleep(1000); continue; }
            if (id > 0 && WIFSTOPPED(status)) {
                int signal = status >> 16 || WSTOPSIG(status) == (SIGTRAP | 0x80) ? 0 : WSTOPSIG(status);
                ptrace(PTRACE_DETACH, id, 0, signal);
            }
            break;
        }
    }
    double start = 0;
    for (int i = 0; i < used && !start; i++) if (lines[i].nr == SYS_execve) start = lines[i].at;
    fprintf(stderr, "0 is %.2f ms on CLOCK_MONOTONIC, %d lines\n", start, used);
    for (int i = 0; i < used; i++) {
        struct line *l = &lines[i];
        printf("%.2f %d %s %s", l->at - start, l->id, l->name, word(l->nr));
        if (l->text[0]) printf(" \"%s\"", l->text);
        else if (l->nr == SYS_ioctl) printf(" %d %c 0x%02x", (int)l->arg[0], (int)(l->arg[1] >> 8 & 0xff) > 32 ? (int)(l->arg[1] >> 8 & 0xff) : '?', (int)(l->arg[1] & 0xff));
        else printf(" %#llx %llu %llu", (unsigned long long)l->arg[0], (unsigned long long)l->arg[1], (unsigned long long)l->arg[2]);
        printf(" = %ld took %.2f%s%s\n", l->result, l->took, l->cost[0] ? " | " : "", l->cost);
    }
    return 0;
}
