/* QEMU plugin, offline lab only: who spends a program's instructions, per frame.
 *
 * A shadow call stack gives every block the group of the nearest caller that has one
 * (core, video, sound ...), so memcpy counts for whoever called it. frame-cost.py
 * writes the symbol list, runs the program and prints the table. Counts are the same
 * on every host. They say nothing about cache misses or time. */
#include <elf.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <qemu-plugin.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

enum { GROUPS = 24, DEPTH = 4096, THREADS = 64, CALLS = 512 };

struct symbol { uint64_t at, size; int file, group; const char *name; };
struct sum { uint64_t instructions, loaded, stored, calls; };
struct block { int function; uint32_t instructions; uint8_t end; uint64_t start, next; bool entry; };
struct call { uint64_t back; int group, function; };
struct thread {
    struct call stack[DEPTH];
    int depth;
    uint8_t end;
    uint64_t back;
    struct sum *now;
};
enum { FALLS, CALLED, RETURNED, JUMPED };

static struct symbol *symbols;
static int count, files, unknown;
static char *file_names[256], group_names[GROUPS][32];
static int groups = 1;                       /* 0: nobody named yet */
static struct sum *table[GROUPS];            /* by function */
static struct thread *threads[THREADS];
static uint64_t syscalls[GROUPS][CALLS];
static uint64_t (*frames)[GROUPS];
static int first, wanted, frame_function = -1;
static volatile int frame = -1;
static volatile bool counting;
static const char *out;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;

static struct mapping { uint64_t start, end, offset; int file; } maps[1024];
static int mapped;

static void die(const char *what)
{
    fprintf(stderr, "frame-cost: %s\n", what);
    exit(1);
}

static void read_maps(void)
{
    char line[1024], path[512];
    FILE *f = fopen("/proc/self/maps", "r");
    mapped = 0;
    while (f && fgets(line, sizeof(line), f)) {
        unsigned long start, end, offset;
        if (sscanf(line, "%lx-%lx %*s %lx %*s %*s %511s", &start, &end, &offset, path) != 4) continue;
        for (int i = 0; i < files; ++i)
            if (!strcmp(path, file_names[i]) && mapped < 1024)
                maps[mapped++] = (struct mapping){start, end, offset, i};
    }
    if (f) fclose(f);
}

static int find(uint64_t host, bool *entry)
{
    for (int tries = 0; tries < 2; ++tries) {
        for (int i = 0; i < mapped; ++i) {
            if (host < maps[i].start || host >= maps[i].end) continue;
            uint64_t at = host - maps[i].start + maps[i].offset;
            int lo = 0, hi = count;
            while (lo < hi) {               /* sorted by file, then place */
                int mid = (lo + hi) / 2;
                if (symbols[mid].file < maps[i].file ||
                    (symbols[mid].file == maps[i].file && symbols[mid].at <= at)) lo = mid + 1;
                else hi = mid;
            }
            if (!lo || symbols[lo - 1].file != maps[i].file) return unknown;
            if (at >= symbols[lo - 1].at + symbols[lo - 1].size) return unknown;
            *entry = at == symbols[lo - 1].at;
            return lo - 1;
        }
        if (!tries) read_maps();
    }
    return unknown;
}

static struct thread *thread(unsigned cpu)
{
    if (cpu >= THREADS) die("too many threads");
    if (!threads[cpu]) {
        threads[cpu] = calloc(1, sizeof(struct thread));
        threads[cpu]->stack[0].function = unknown;
    }
    return threads[cpu];
}

static void total(uint64_t *into)
{
    for (int g = 0; g < groups; ++g) {
        into[g] = 0;
        for (int i = 0; i <= count; ++i) into[g] += table[g][i].instructions;
    }
}

static void next_frame(void)
{
    int now = __atomic_add_fetch(&frame, 1, __ATOMIC_SEQ_CST);
    if (now >= first && now <= first + wanted) total(frames[now - first]);
    counting = now >= first && now < first + wanted;
}

static void run(unsigned cpu, void *data)
{
    const struct block *b = data;
    struct thread *t = thread(cpu);
    if (t->end == CALLED) {
        if (t->depth < DEPTH - 1) {
            t->stack[t->depth + 1].group = t->stack[t->depth].group;
            ++t->depth;
            t->stack[t->depth].back = t->back;
        }
    } else if (t->end == RETURNED) {
        int d = t->depth;
        while (d > 0 && t->stack[d].back != b->start) --d;
        if (d > 0) t->depth = d - 1;
    }
    struct call *c = &t->stack[t->depth];
    c->function = b->function;
    if (b->entry && b->function < count) {
        /* A call counts for the group that made it. */
        if (counting) __atomic_fetch_add(&table[c->group][b->function].calls, 1, __ATOMIC_RELAXED);
        if (symbols[b->function].group) c->group = symbols[b->function].group;
        if (b->function == frame_function) next_frame();
    }
    t->end = b->end;
    t->back = b->next;
    t->now = &table[c->group][b->function];
    if (counting) __atomic_fetch_add(&t->now->instructions, b->instructions, __ATOMIC_RELAXED);
}

static void touch(unsigned cpu, qemu_plugin_meminfo_t info, uint64_t address, void *data)
{
    (void)address; (void)data;
    if (!counting) return;
    struct sum *s = thread(cpu)->now;
    uint64_t *where = qemu_plugin_mem_is_store(info) ? &s->stored : &s->loaded;
    __atomic_fetch_add(where, 1ull << qemu_plugin_mem_size_shift(info), __ATOMIC_RELAXED);
}

static void clear_line(unsigned cpu, void *data)
{
    (void)data;
    if (counting) __atomic_fetch_add(&thread(cpu)->now->stored, 64, __ATOMIC_RELAXED);
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    (void)id;
    size_t n = qemu_plugin_tb_n_insns(tb);
    struct block *b = calloc(1, sizeof(*b));
    uint32_t word = 0;
    pthread_mutex_lock(&lock);
    b->function = find((uint64_t)qemu_plugin_insn_haddr(qemu_plugin_tb_get_insn(tb, 0)), &b->entry);
    pthread_mutex_unlock(&lock);
    b->start = qemu_plugin_tb_vaddr(tb);
    b->instructions = n;
    b->next = b->start + 4 * n;
    qemu_plugin_register_vcpu_tb_exec_cb(tb, run, QEMU_PLUGIN_CB_NO_REGS, b);
    for (size_t i = 0; i < n; ++i) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, i);
        qemu_plugin_insn_data(insn, &word, 4);
        if ((word & 0xffffffe0) == 0xd50b7420)      /* DC ZVA, 64 bytes on the A53 too */
            qemu_plugin_register_vcpu_insn_exec_cb(insn, clear_line, QEMU_PLUGIN_CB_NO_REGS, NULL);
        else
            qemu_plugin_register_vcpu_mem_cb(insn, touch, QEMU_PLUGIN_CB_NO_REGS, QEMU_PLUGIN_MEM_RW, NULL);
    }
    if ((word & 0xfc000000) == 0x94000000 || (word & 0xfffffc1f) == 0xd63f0000) b->end = CALLED;
    else if ((word & 0xfffffc1f) == 0xd65f0000) b->end = RETURNED;
    else if ((word & 0xfffffc1f) == 0xd61f0000) b->end = JUMPED;
    else b->end = FALLS;
}

static void system_call(qemu_plugin_id_t id, unsigned cpu, int64_t number, uint64_t a, uint64_t b,
                        uint64_t c, uint64_t d, uint64_t e, uint64_t f, uint64_t g, uint64_t h)
{
    (void)id; (void)a; (void)b; (void)c; (void)d; (void)e; (void)f; (void)g; (void)h;
    struct thread *t = thread(cpu);
    if (counting && number >= 0 && number < CALLS)
        __atomic_fetch_add(&syscalls[t->stack[t->depth].group][number], 1, __ATOMIC_RELAXED);
}

static void finish(qemu_plugin_id_t id, void *data)
{
    (void)id; (void)data;
    FILE *f = fopen(out, "w");
    if (!f) die("cannot write the result");
    fprintf(f, "frames %d\n", frame - first < wanted ? frame - first : wanted);
    for (int g = 0; g < groups; ++g) fprintf(f, "group %d %s\n", g, g ? group_names[g] : "other");
    for (int i = 0; i < wanted && first + i + 1 <= frame; ++i) {
        fprintf(f, "frame");
        for (int g = 0; g < groups; ++g)
            fprintf(f, " %llu", (unsigned long long)(frames[i + 1][g] - frames[i][g]));
        fputc('\n', f);
    }
    for (int g = 0; g < groups; ++g) {
        for (int i = 0; i <= count; ++i) {
            struct sum *s = &table[g][i];
            if (!s->instructions && !s->calls) continue;
            fprintf(f, "cost %d %llu %llu %llu %llu %s %s\n", g, (unsigned long long)s->instructions,
                    (unsigned long long)s->loaded, (unsigned long long)s->stored, (unsigned long long)s->calls,
                    i < count ? strrchr(file_names[symbols[i].file], '/') + 1 : "-",
                    i < count ? symbols[i].name : "-");
        }
        for (int n = 0; n < CALLS; ++n)
            if (syscalls[g][n]) fprintf(f, "syscall %d %d %llu\n", g, n, (unsigned long long)syscalls[g][n]);
    }
    if (fclose(f)) die("cannot write the result");
}

static int group_of(const char *name)
{
    if (!strcmp(name, "-")) return 0;
    for (int i = 1; i < groups; ++i)
        if (!strcmp(group_names[i], name)) return i;
    if (groups == GROUPS) die("too many groups");
    snprintf(group_names[groups], sizeof(group_names[0]), "%s", name);
    return groups++;
}

/* "file PATH", then its symbols in order: "PLACE SIZE GROUP NAME", places are file offsets. */
static void read_symbols(const char *path, const char *mark)
{
    char line[2048], name[1500], group[32];
    FILE *f = fopen(path, "r");
    int room = 0;
    if (!f) die("no symbol list");
    while (fgets(line, sizeof(line), f)) {
        unsigned long at, size;
        if (!strncmp(line, "file ", 5)) {
            if (files == 256) die("too many files");
            line[strcspn(line, "\n")] = 0;
            file_names[files++] = strdup(line + 5);
        } else if (sscanf(line, "%lx %lx %31s %1499s", &at, &size, group, name) == 4) {
            if (count == room) symbols = realloc(symbols, (room = room ? room * 2 : 4096) * sizeof(*symbols));
            symbols[count] = (struct symbol){at, size, files - 1, group_of(group), strdup(name)};
            if (!strcmp(name, mark) && frame_function < 0) frame_function = count;
            ++count;
        }
    }
    fclose(f);
    unknown = count;
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info, int argc, char **argv)
{
    const char *list = NULL, *mark = NULL;
    (void)info;
    for (int i = 0; i < argc; ++i) {
        if (!strncmp(argv[i], "symbols=", 8)) list = argv[i] + 8;
        else if (!strncmp(argv[i], "mark=", 5)) mark = argv[i] + 5;
        else if (!strncmp(argv[i], "out=", 4)) out = strdup(argv[i] + 4);
        else if (!strncmp(argv[i], "skip=", 5)) first = atoi(argv[i] + 5);
        else if (!strncmp(argv[i], "frames=", 7)) wanted = atoi(argv[i] + 7);
        else die("unknown argument");
    }
    if (!list || !mark || !out || first < 0 || wanted < 1) die("symbols, mark, out, skip and frames");
    read_symbols(list, mark);
    if (frame_function < 0) die("the frame mark is not in the symbol list");
    for (int g = 0; g < groups; ++g) table[g] = calloc(count + 1, sizeof(struct sum));
    frames = calloc(wanted + 1, sizeof(*frames));
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    qemu_plugin_register_vcpu_syscall_cb(id, system_call);
    qemu_plugin_register_atexit_cb(id, finish, NULL);
    return 0;
}
