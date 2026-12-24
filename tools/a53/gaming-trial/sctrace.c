// Lab only. sctrace PID FILE: every system call of PID's threads until it ends, by ptrace (the system has no strace and its kernel no trace events). It slows the program:
// read which calls there are and in what order, and take the times from sched.c. "C begin_us end_us tid nr ret a0 a1 a2 a3 [path]", begin and end in CLOCK_MONOTONIC; end 0: never came back.
// "G us tid signal"  "X us tid"
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ptrace.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <time.h>
typedef unsigned long long U;
static U us(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000ull + t.tv_nsec / 1000; }
static struct T { int tid; U at, nr, a[4]; char path[128]; } T[256];
static struct T *get(int tid) { struct T *f = 0; for (int i = 0; i < 256; i++) { if (T[i].tid == tid) return T + i; if (!T[i].tid && !f) f = T + i; } if (!f) exit(3); f->tid = tid; f->at = 0; return f; }
static int path_arg(U nr) { switch (nr) { case 33: case 34: case 35: case 48: case 56: case 78: case 79: case 276: return 1; case 38: return 1; case 49: case 221: case 43: case 45: return 0; } return -1; }
static FILE *o;
static void put(struct T *t, U end, long long ret) { fprintf(o, "C %llu %llu %d %llu %lld %llx %llx %llx %llx %s\n", t->at, end, t->tid, t->nr, ret, t->a[0], t->a[1], t->a[2], t->a[3], t->path); t->at = 0; }
int main(int c, char **v) {
    if (c < 3 || !(o = fopen(v[2], "w"))) return 2;
    static char b[4 << 20]; setvbuf(o, b, _IOFBF, sizeof b); int pid = atoi(v[1]), n = 0; char p[64]; long opt = PTRACE_O_TRACESYSGOOD | PTRACE_O_TRACECLONE;
    for (int round = 0; round < 3; round++) { snprintf(p, sizeof p, "/proc/%d/task", pid); DIR *d = opendir(p); struct dirent *e; if (!d) return 1;
        while ((e = readdir(d))) { int t = atoi(e->d_name); if (t && !ptrace(PTRACE_SEIZE, t, 0, opt)) { ptrace(PTRACE_INTERRUPT, t, 0, 0); n++; } } closedir(d); }
    fprintf(stderr, "%d threads\n", n); fclose(stderr);   // the caller waits for this line
    for (;;) { int st, t = waitpid(-1, &st, __WALL); if (t < 0) { if (errno == EINTR) continue; break; }
        struct T *x = get(t); U now = us(); int sig = 0;
        if (WIFEXITED(st) || WIFSIGNALED(st)) { if (x->at) put(x, 0, 0); fprintf(o, "X %llu %d\n", now, t); x->tid = 0; continue; }
        if (!WIFSTOPPED(st)) continue;
        int s = WSTOPSIG(st), ev = st >> 16;
        if (s == (SIGTRAP | 0x80)) { struct __ptrace_syscall_info i; if (ptrace(PTRACE_GET_SYSCALL_INFO, t, sizeof i, &i) > 0) {
                if (i.op == PTRACE_SYSCALL_INFO_ENTRY) { x->nr = i.entry.nr; for (int j = 0; j < 4; j++) x->a[j] = i.entry.args[j]; x->path[0] = 0; int k = path_arg(x->nr);
                    if (k >= 0) { U a = i.entry.args[k]; struct iovec l = {x->path, 127}, r = {(void *)a, 127 < 4096 - (a & 4095) ? 127 : 4096 - (a & 4095)}; long q = process_vm_readv(t, &l, 1, &r, 1, 0); x->path[q > 0 ? q : 0] = 0; for (char *z = x->path; *z; z++) if (*z == '\n' || *z == ' ') *z = '_'; }
                    x->at = us(); }
                else if (i.op == PTRACE_SYSCALL_INFO_EXIT && x->at) put(x, now, i.exit.rval); } }
        else if (ev == PTRACE_EVENT_STOP) { if (s == SIGSTOP || s == SIGTSTP || s == SIGTTIN || s == SIGTTOU) { ptrace(PTRACE_LISTEN, t, 0, 0); continue; } }
        else if (!ev) { sig = s; fprintf(o, "G %llu %d %d\n", now, t, s); }
        ptrace(PTRACE_SYSCALL, t, 0, sig); }
    fclose(o); return 0; }
