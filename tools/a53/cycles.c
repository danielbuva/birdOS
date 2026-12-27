/* How many cycles would our Cortex-A53 take for this run, and which instruction loses
 * them? A QEMU plugin: it follows every executed instruction through a model of the
 * core's two-way in-order pipeline. Offline lab only.
 *
 * The rules are the ones core_model.py measured on handheld A (docs/CORTEX_A53.md).
 * The result is an estimate for ranking changes, checked against A's own counters.
 * Only the handheld decides.
 *
 *     qemu-aarch64 -plugin cycles.so,out=FILE PROGRAM...
 * Add ,window=on to count only the instructions between two HINT #42 markers.
 * This starts with empty model caches and excludes the markers themselves.
 *
 * FILE.json holds the totals by cause: whole cycles lost, and "alone_", the times an
 * instruction started without a partner because of the next one. FILE.lines holds, for
 * each instruction address, how often it ran, the cycles up to its start, those of them
 * that were lost, and the largest cause. cycles.py reads them.
 *
 * It also follows the start of a whole system on one core (cycles.py start):
 *     stop=ADDRESS       write the result when this address runs
 *     at=ADDRESS+...     and the cycle at which each of these first ran
 *     map=FILE           lines of "from to new": where code would lie in another order
 * Only with stop= does code that is not in the level 2 cache wait for memory, does a line
 * beside one that was just missed cost NEXT_WAIT, and is a device's register no memory. */
#include <glib.h>
#include <inttypes.h>
#include <qemu-plugin.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

/* Where a reader takes its operand. The same register reaches each place at another time. */
enum place { TESTED, LATE, EARLY, ADDRESS, DATA, V_ADD, V_OTHER, V_SUM, PLACES };
/* What made a result, with its delay to each place: a reader may start that many cycles later. */
enum maker { PLAIN, SHIFTED, TWO_STEP, LOADED, LOADED_NARROW, LOADED2, MULTIPLIED, MULTIPLIED64, BASE, SETS_FLAGS, VEC_ADD, VEC_SHIFT, VEC_MUL, FLOAT, FMA, V_LOADED, DIVIDED, MAKERS };
static const uint8_t delay[MAKERS][PLACES] = {
    /*              test late early addr data v_add v_other v_sum */
    [PLAIN]      = {   0,  1,  1,   2,   1,   1,    2,     1 },
    [SHIFTED]    = {   1,  1,  2,   3,   1,   1,    2,     1 },
    [TWO_STEP]   = {   1,  1,  2,   4,   1,   1,    2,     1 },
    [LOADED_NARROW]={  2,  2,  3,   4,   1,   2,    3,     2 },
    [LOADED]     = {   2,  2,  3,   3,   1,   2,    3,     2 },
    [LOADED2]    = {   3,  3,  4,   4,   2,   3,    4,     3 },
    [MULTIPLIED] = {   2,  2,  3,   5,   1,   2,    3,     2 },
    [MULTIPLIED64]={   3,  3,  4,   6,   2,   3,    4,     3 },
    [BASE]       = {   0,  2,  2,   2,   1,   1,    1,     1 },
    [SETS_FLAGS] = {   0,  0,  1,   1,   1,   1,    1,     1 },
    [VEC_ADD]    = {   2,  2,  3,   3,   2,   2,    3,     2 },
    [VEC_SHIFT]  = {   1,  1,  2,   2,   1,   1,    2,     1 },
    [VEC_MUL]    = {   3,  3,  4,   4,   3,   3,    4,     3 },
    [FLOAT]      = {   3,  3,  4,   4,   3,   3,    4,     1 },
    [FMA]        = {   7,  7,  8,   8,   7,   7,    8,     4 },
    [V_LOADED]   = {   2,  2,  3,   3,   2,   2,    3,     1 },
    [DIVIDED]    = { 12, 12, 13,  13,  12,  12,   13,    12 },
};
enum cause { WORK, QUEUE, ICACHE, GUESS, INTERLOCK, ADDRESS_WAIT, SIMD, MISS, PORT, UNIT, CAUSES };
static const char *const cause_names[CAUSES] = {
    "work", "taken_branch", "icache", "wrong_guess", "interlock", "address", "simd", "load_miss", "port", "unit",
};
enum kind { ORDINARY, JUMP, CONDITIONAL, INDIRECT, CALL, INDIRECT_CALL, RETURN };
enum { ZERO = 31, FLAGS = 64, NONE = 255, REGISTERS = 65 };

struct insn {
    uint64_t address, runs, cycles, lost, by[CAUSES], halves[CAUSES];
    uint8_t reads[6], read_place[6], writes[4], write_maker[4], n_read, n_write;
    bool mark;
    uint64_t place;
    uint32_t word;
    uint16_t step;
    uint8_t kind, port, three, alone, slots_after, vector, float_half, memory, store, bytes;
};

static struct {
    uint64_t cycle, ready[REGISTERS][PLACES], port_free, unit_free;
    bool missed[REGISTERS], port_long;
    unsigned slots, three, branch, vector;
    /* fetch */
    uint64_t fetch, starts[16];
    unsigned position;
    bool second_half, target_first, branch_pair;
    uint64_t btic_from, btic_to;
    uint32_t history;
    struct { uint64_t cycle, from, to; } stored[4];
    unsigned store_count;
    uint64_t returns[8];
    unsigned top;
} core;
static struct insn *last;
static uint64_t last_memory;
static bool last_has_memory;
static uint64_t totals[CAUSES], halves[CAUSES], executed, taken_branches, wrong, data_misses, code_misses, l2_misses;
static uint8_t guesses[4096];
static struct { uint64_t tag, target; } indirect[256];
static GHashTable *lines;
static GPtrArray *replaced;
static GArray *marks;
static bool window;
static unsigned boundaries;
static char *out_name;
static struct { uint64_t address, cycle, executed; } steps[4096];
static unsigned n_steps;
static struct { uint64_t from, to, add; } *moved;
static unsigned n_moved;
static uint64_t stop_at, code_far, code_next, data_far, data_next;
static bool stopped;

/* ---- caches: least recently used, 64-byte lines ---- */
struct cache { unsigned sets, ways; uint64_t *tag, *age, now; };
static struct cache l1d = { .sets = 128, .ways = 4 }, l1i = { .sets = 256, .ways = 2 }, l2 = { .sets = 1024, .ways = 16 };

static bool hit(struct cache *c, uint64_t address)
{
    uint64_t line = address >> 6, set = line % c->sets;
    uint64_t *tag = c->tag + set * c->ways, *age = c->age + set * c->ways;
    unsigned oldest = 0;
    for (unsigned w = 0; w < c->ways; w++) {
        if (tag[w] == line + 1) {
            age[w] = ++c->now;
            return true;
        }
        if (age[w] < age[oldest])
            oldest = w;
    }
    tag[oldest] = line + 1;
    age[oldest] = ++c->now;
    return false;
}

/* ---- decoding: only what the pipeline cares about ---- */
static void reads(struct insn *i, unsigned r, enum place place, bool stack)
{
    if ((r == ZERO && !stack) || i->n_read == 6)
        return;
    i->reads[i->n_read] = (uint8_t)r;
    i->read_place[i->n_read++] = (uint8_t)place;
}

static void writes(struct insn *i, unsigned r, enum maker maker, bool stack)
{
    if ((r == ZERO && !stack) || i->n_write == 4)
        return;
    i->writes[i->n_write] = (uint8_t)r;
    i->write_maker[i->n_write++] = (uint8_t)maker;
}
#define V(r) (32 + (r))

static void decode_branch(struct insn *i, uint32_t w)
{
    if ((w & 0x7c000000) == 0x14000000) {
        i->kind = w >> 31 ? CALL : JUMP;
        if (w >> 31)
            writes(i, 30, PLAIN, false);
    } else if ((w & 0xff000000) == 0x54000000) {
        i->kind = CONDITIONAL;
        reads(i, FLAGS, LATE, true);
    } else if ((w & 0x7c000000) == 0x34000000) {
        i->kind = CONDITIONAL;
        reads(i, w & 31, TESTED, false);
    } else if ((w & 0xfe000000) == 0xd6000000) {
        unsigned op = w >> 21 & 15;
        i->kind = op == 1 ? INDIRECT_CALL : op == 2 ? RETURN : INDIRECT;
        reads(i, w >> 5 & 31, LATE, false);
        if (op == 1)
            writes(i, 30, PLAIN, false);
    } else if (w == 0xd503255f) {
        i->mark = true;
    } else if ((w & 0xfffff01f) != 0xd503201f) {    /* not a hint */
        i->alone = 1;
        if ((w & 0xfff00000) == 0xd5300000)
            writes(i, w & 31, LOADED, false);
    }
}

static void decode_immediate(struct insn *i, uint32_t w)
{
    unsigned rd = w & 31, rn = w >> 5 & 31, sets = w >> 29 & 3;
    switch (w >> 23 & 7) {
    case 0: case 1:
        writes(i, rd, PLAIN, false);
        break;
    case 2: case 3:
        reads(i, rn, LATE, true);
        writes(i, rd, PLAIN, !(sets & 1));
        if (sets & 1)
            writes(i, FLAGS, SETS_FLAGS, true);
        break;
    case 4:
        reads(i, rn, LATE, false);
        writes(i, rd, PLAIN, sets != 3);
        if (sets == 3)
            writes(i, FLAGS, SETS_FLAGS, true);
        break;
    case 5:
        if (sets == 3)
            reads(i, rd, LATE, false);
        writes(i, rd, PLAIN, false);
        break;
    case 6:
        reads(i, rn, EARLY, false);
        if (sets == 1)
            reads(i, rd, LATE, false);
        writes(i, rd, SHIFTED, false);
        break;
    default:
        reads(i, rn, EARLY, false);
        reads(i, w >> 16 & 31, EARLY, false);
        writes(i, rd, SHIFTED, false);
    }
}

static void decode_register(struct insn *i, uint32_t w)
{
    unsigned rd = w & 31, rn = w >> 5 & 31, rm = w >> 16 & 31, group = w >> 21 & 0xff;
    if ((w >> 24 & 0x1f) == 0x0a || (w >> 24 & 0x1f) == 0x0b) {
        bool logic = (w >> 24 & 0x1f) == 0x0a, extended = !logic && (w >> 21 & 1);
        bool plain = !extended && !(w >> 10 & 63), sets = logic ? (w >> 29 & 3) == 3 : (w >> 29 & 1);
        reads(i, rn, LATE, extended);
        reads(i, rm, plain ? LATE : EARLY, false);
        writes(i, rd, plain ? PLAIN : TWO_STEP, extended && !sets);
        if (sets)
            writes(i, FLAGS, SETS_FLAGS, true);
        return;
    }
    if ((w >> 24 & 0x1f) == 0x1b) {
        unsigned kind = group & 7;
        bool wide = w >> 31 && !kind, high = kind == 2 || kind == 6;
        reads(i, rn, EARLY, false);
        reads(i, rm, EARLY, false);
        reads(i, w >> 10 & 31, EARLY, false);
        writes(i, rd, wide || high ? MULTIPLIED64 : MULTIPLIED, false);
        i->three = 1;
        i->slots_after = high ? 3 : wide ? 1 : 0;
        i->alone = high;
        return;
    }
    switch (group & 0xf) {
    case 0:
        reads(i, FLAGS, LATE, true);
        reads(i, rn, LATE, false);
        reads(i, rm, LATE, false);
        writes(i, rd, PLAIN, false);
        if (w >> 29 & 1)
            writes(i, FLAGS, SETS_FLAGS, true);
        break;
    case 2:
        reads(i, FLAGS, LATE, true);
        reads(i, rn, LATE, false);
        if (!(w >> 11 & 1))
            reads(i, rm, LATE, false);
        writes(i, FLAGS, SETS_FLAGS, true);
        break;
    case 4:
        reads(i, FLAGS, LATE, true);
        reads(i, rn, LATE, false);
        reads(i, rm, LATE, false);
        writes(i, rd, TWO_STEP, false);
        break;
    default:
        if (w >> 30 & 1) {
            reads(i, rn, EARLY, false);
            writes(i, rd, SHIFTED, false);
        } else {
            unsigned op = w >> 10 & 63;
            reads(i, rn, EARLY, false);
            reads(i, rm, EARLY, false);
            i->three = 1;
            if (op == 2 || op == 3) {
                i->alone = 1;
                writes(i, rd, DIVIDED, false);
            } else {
                writes(i, rd, op >= 16 ? LOADED : PLAIN, false);
            }
        }
    }
}

static void decode_memory(struct insn *i, uint32_t w)
{
    unsigned rt = w & 31, rn = w >> 5 & 31, size = w >> 30;
    bool v = w >> 26 & 1;
    i->memory = 1;
    i->port = 1;
    i->float_half = v;      /* a vector register's access needs half of the vector unit */
    if ((w & 0x3b000000) == 0x18000000) {
        if (size == 3)
            return;
        writes(i, v ? V(rt) : rt, v ? V_LOADED : LOADED, false);
        if (v && size == 2)
            i->port = 2, i->alone = 1;
        i->bytes = 4;
        return;
    }
    reads(i, rn, ADDRESS, true);
    if ((w & 0x3a000000) == 0x28000000) {
        unsigned rt2 = w >> 10 & 31, mode = w >> 23 & 3;
        bool load = w >> 22 & 1;
        unsigned bytes = v ? 4u << size : size == 2 ? 8 : 4;
        i->bytes = (uint8_t)(2 * bytes);
        if (load) {
            writes(i, v ? V(rt) : rt, v ? V_LOADED : LOADED, false);
            writes(i, v ? V(rt2) : rt2, v ? V_LOADED : bytes == 8 ? LOADED2 : LOADED, false);
            i->port = (uint8_t)(bytes / 4);
            if (i->port < 1)
                i->port = 1;
            if (bytes >= 8 || !v)
                i->alone = 1;
        } else {
            reads(i, v ? V(rt) : rt, DATA, false);
            reads(i, v ? V(rt2) : rt2, DATA, false);
            i->store = 1;
            i->port = bytes == 16 ? 2 : 1;
            i->alone = bytes == 16;
            i->three = !v;
        }
        if (mode == 1 || mode == 3)
            writes(i, rn, BASE, true);
        return;
    }
    if ((w & 0x3f000000) == 0x08000000) {
        bool load = w >> 22 & 1;
        i->alone = 1;
        if (load)
            writes(i, rt, LOADED, false);
        else {
            reads(i, rt, DATA, false);
            i->store = 1;
            if (!(w >> 23 & 1))
                writes(i, w >> 16 & 31, LOADED, false);
        }
        return;
    }
    if ((w & 0x3a000000) == 0x38000000) {
        unsigned op = w >> 22 & 3, index = w >> 10 & 3;
        bool scaled = w >> 24 & 1, by_register = !scaled && (w >> 21 & 1) && index == 2;
        bool load = v ? op & 1 : op != 0, quad = v && op >= 2;
        i->bytes = quad ? 16 : (uint8_t)(1u << size);
        if (!v && size == 3 && op == 2) {           /* prefetch */
            i->memory = 0;
            if (by_register)
                reads(i, w >> 16 & 31, ADDRESS, false);
            return;
        }
        if (by_register)
            reads(i, w >> 16 & 31, ADDRESS, false);
        if (load) {
            writes(i, v ? V(rt) : rt, v ? V_LOADED : size == 3 ? LOADED : LOADED_NARROW, false);
            if (quad)
                i->port = 2, i->alone = 1;
        } else {
            reads(i, v ? V(rt) : rt, DATA, false);
            i->store = 1;
            i->three = by_register;
        }
        if (!scaled && !(w >> 21 & 1) && (index == 1 || index == 3))
            writes(i, rn, BASE, true);
        return;
    }
    if ((w & 0xbe000000) == 0x0c000000) {           /* vector structures */
        bool load = w >> 22 & 1, one_lane = w >> 24 & 1;
        unsigned op = w >> 12 & 15, many = 1;
        if (!one_lane)
            many = op == 7 ? 1 : op == 10 || op == 8 ? 2 : op == 6 || op == 4 ? 3 : 4;
        for (unsigned k = 0; k < many; k++) {
            if (load)
                writes(i, V((rt + k) & 31), V_LOADED, false);
            else
                reads(i, V((rt + k) & 31), DATA, false);
        }
        if (one_lane && load)
            reads(i, V(rt), V_ADD, false);
        i->store = !load;
        i->port = (uint8_t)(one_lane ? 1 : many * (w >> 30 & 1 ? 2 : 1));
        i->alone = i->port > 1;
        if (w >> 23 & 1) {
            if ((w >> 16 & 31) != 31)
                reads(i, w >> 16 & 31, ADDRESS, false);
            writes(i, rn, BASE, true);
        }
    }
}

static void decode_vector(struct insn *i, uint32_t w)
{
    unsigned rd = w & 31, rn = w >> 5 & 31, rm = w >> 16 & 31, high = w >> 24;
    bool full = w >> 30 & 1;
    if ((high & 0x7f) == 0x1f) {
        i->float_half = 1;
        reads(i, V(rn), V_OTHER, false);
        reads(i, V(rm), V_OTHER, false);
        reads(i, V(w >> 10 & 31), V_SUM, false);
        writes(i, V(rd), FMA, false);
        return;
    }
    if ((high & 0x7f) == 0x1e) {
        i->float_half = 1;
        unsigned low = w >> 10 & 63;
        if (!(w >> 21 & 1) || !low) {
            unsigned op = w >> 16 & 7;
            bool to_vector = op == 2 || op == 3 || op == 7;
            bool move = (w >> 21 & 1) && op >= 6;
            if (to_vector) {
                reads(i, rn, move ? DATA : LATE, false);
                writes(i, V(rd), move ? VEC_SHIFT : FLOAT, false);
            } else {
                reads(i, V(rn), move ? DATA : V_OTHER, false);
                writes(i, rd, move ? MULTIPLIED : FLOAT, false);
            }
        } else if ((low & 0x1f) == 0x10) {
            reads(i, V(rn), V_OTHER, false);
            writes(i, V(rd), (w >> 15 & 63) < 3 ? VEC_SHIFT : FLOAT, false);
        } else if ((low & 0xf) == 8) {
            reads(i, V(rn), V_OTHER, false);
            if (!(w >> 3 & 1))
                reads(i, V(rm), V_OTHER, false);
            writes(i, FLAGS, PLAIN, true);
        } else if ((low & 7) == 4) {
            writes(i, V(rd), VEC_SHIFT, false);
        } else {
            reads(i, V(rn), V_OTHER, false);
            reads(i, V(rm), V_OTHER, false);
            if ((low & 3) == 1) {
                reads(i, FLAGS, LATE, true);
                writes(i, FLAGS, PLAIN, true);
            } else if ((low & 3) == 3) {
                reads(i, FLAGS, LATE, true);
                writes(i, V(rd), FLOAT, false);
            } else {
                writes(i, V(rd), (w >> 12 & 15) == 1 ? DIVIDED : FLOAT, false);
            }
        }
        return;
    }
    bool scalar = high >> 4 & 1, element = high & 1, u = w >> 29 & 1;
    i->vector = full && !scalar ? 2 : 1;
    if (!element && (w >> 21 & 7) == 0 && (w >> 10 & 1) && !(w >> 15 & 1)) {   /* copies between lanes */
        unsigned op = w >> 11 & 15;
        if (!u && (op == 5 || op == 7)) {
            i->vector = 1;
            reads(i, V(rn), V_OTHER, false);
            writes(i, rd, MULTIPLIED, false);
        } else {
            if (!u && (op == 1 || op == 3))
                reads(i, rn, LATE, false);
            else
                reads(i, V(rn), V_OTHER, false);
            if (u || op == 3)
                reads(i, V(rd), V_ADD, false);
            i->vector = 1;
            writes(i, V(rd), VEC_SHIFT, false);
        }
        return;
    }
    if (!element && !(w >> 21 & 1)) {                /* tables, zips, extracts */
        reads(i, V(rn), V_OTHER, false);
        reads(i, V(rm), V_OTHER, false);
        writes(i, V(rd), VEC_SHIFT, false);
        return;
    }
    if (element && (w >> 10 & 1)) {
        if (!(w >> 19 & 15) && !scalar) {            /* a constant */
            if ((w >> 12 & 1) && (w >> 12 & 15) < 12)
                reads(i, V(rd), V_ADD, false);
            writes(i, V(rd), VEC_SHIFT, false);
            return;
        }
        unsigned op = w >> 11 & 31;
        bool sum = op == 2 || op == 6 || (u && (op == 8 || op == 10));
        bool narrow = op >= 16 && op < 20;
        reads(i, V(rn), op >= 28 ? V_OTHER : V_ADD, false);
        if (sum || (narrow && full))
            reads(i, V(rd), V_ADD, false);
        writes(i, V(rd), op >= 28 ? FLOAT : sum || op >= 12 ? VEC_ADD : VEC_SHIFT, false);
        if (narrow || op == 20)
            i->vector = scalar ? 1 : 2;
        return;
    }
    if (element) {                                   /* by one lane */
        unsigned op = w >> 12 & 15;
        bool is_float = (op & 3) == 1;
        bool sum = op < 8;
        reads(i, V(rn), V_OTHER, false);
        reads(i, V((w >> 22 & 3) == 1 && !is_float ? rm & 15 : rm), V_OTHER, false);
        if (sum)
            reads(i, V(rd), is_float ? V_SUM : V_SUM, false);
        writes(i, V(rd), is_float ? sum ? FMA : FLOAT : VEC_MUL, false);
        if (!is_float && (op & 3) == 2)
            i->vector = 2;
        return;
    }
    if (w >> 10 & 1) {                               /* three of one shape */
        unsigned op = w >> 11 & 31;
        reads(i, V(rm), op == 18 || op == 19 || op == 22 || op >= 24 ? V_OTHER : V_ADD, false);
        reads(i, V(rn), op == 18 || op == 19 || op == 22 || op >= 24 ? V_OTHER : V_ADD, false);
        if (op == 18 || op == 15 || op == 25 || (op == 3 && u && (w >> 22 & 3)))
            reads(i, V(rd), op == 25 || op == 18 ? V_SUM : V_ADD, false);
        writes(i, V(rd), op == 25 ? FMA : op >= 24 ? op == 31 && u ? DIVIDED : FLOAT : op == 18 || op == 19 || op == 22 ? VEC_MUL
               : op == 3 ? VEC_SHIFT : VEC_ADD, false);
        return;
    }
    if ((w >> 10 & 3) == 0) {                        /* long and narrow */
        unsigned op = w >> 12 & 15;
        bool mul = op >= 8;
        i->vector = 2;
        reads(i, V(rn), mul ? V_OTHER : V_ADD, false);
        reads(i, V(rm), mul ? V_OTHER : V_ADD, false);
        if (op == 5 || op == 7 || op == 8 || op == 9 || op == 10 || op == 11 || ((op == 4 || op == 6) && full))
            reads(i, V(rd), mul ? V_SUM : V_ADD, false);
        writes(i, V(rd), mul ? VEC_MUL : VEC_ADD, false);
        return;
    }
    unsigned op = w >> 12 & 31;                      /* one register */
    bool is_float = (op >= 12 && (w >> 23 & 1)) || op >= 24 || op == 29;
    reads(i, V(rn), is_float ? V_OTHER : V_ADD, false);
    if ((op == 18 || op == 20 || op == 22) && full)
        reads(i, V(rd), V_ADD, false);
    writes(i, V(rd), is_float ? FLOAT : VEC_ADD, false);
}

static struct insn *decode(uint64_t address, uint32_t w)
{
    struct insn *i = g_new0(struct insn, 1);
    i->address = address;
    switch (w >> 25 & 15) {
    case 8: case 9: decode_immediate(i, w); break;
    case 10: case 11: decode_branch(i, w); break;
    case 4: case 6: case 12: case 14: decode_memory(i, w); break;
    case 5: case 13: decode_register(i, w); break;
    case 7: case 15: decode_vector(i, w); break;
    default: i->alone = 1;
    }
    return i;
}

/* ---- the pipeline ---- */
enum { TAKEN = 2, VIA_REGISTER = 1, WRONG = 9, L2_WAIT = 11, RAM_WAIT = 270, CODE_WAIT = 12, QUEUE_SIZE = 8 };
/* Lines in a row, measured on B with line-cost.c (docs/CORTEX_A53.md, Memory): data costs the whole wait three times,
 * then the core fetches ahead. Code is fetched ahead one line at a time, so every second line of a row costs the whole wait. */
enum { DATA_ALONE = 3, DATA_AHEAD = 60, CODE_AHEAD = 18 };

static uint64_t code_wait(uint64_t place)
{
    static uint64_t before;
    static bool ahead; /* the last line went to the memory and asked for this one too */
    bool here = ahead && place >> 6 == before + 1, row = place >> 6 == before + 1;
    before = place >> 6;
    ahead = false;
    if (hit(&l2, place))
        return CODE_WAIT;
    ahead = row && !here;
    *(here ? &code_next : &code_far) += 1;
    return here ? CODE_AHEAD : RAM_WAIT;
}

static unsigned data_wait(uint64_t address)
{
    static uint64_t rows[8];
    static unsigned length[8], oldest;
    unsigned k;
    for (k = 0; k < 8; k++)
        if (rows[k] + 1 == address >> 6 || rows[k] - 1 == address >> 6) {
            rows[k] = address >> 6;
            if (++length[k] <= DATA_ALONE)
                break;
            data_next++;
            return DATA_AHEAD;
        }
    if (k == 8) {
        k = oldest++ & 7;
        rows[k] = address >> 6;
        length[k] = 1;
    }
    data_far++;
    return RAM_WAIT;
}

static void new_cycle(uint64_t to)
{
    core.cycle = to > core.unit_free ? to : core.unit_free;
    core.slots = core.three = core.branch = core.vector = 0;
}

static bool guessed(const struct insn *i, uint64_t next, bool taken)
{
    if (i->kind == CONDITIONAL) {
        uint8_t *g = &guesses[((uint32_t)(i->address >> 2) * 0x9e3779b1u >> 20) ^ core.history];
        bool guess = *g > 1;
        if (taken && *g < 3)
            ++*g;
        if (!taken && *g)
            --*g;
        core.history = (core.history << 1 | taken) & 255;
        return guess == taken;
    }
    if (i->kind == CALL || i->kind == INDIRECT_CALL)
        core.returns[core.top++ & 7] = i->address + 4;
    if (i->kind == RETURN)
        return core.returns[--core.top & 7] == next;
    if (i->kind == INDIRECT || i->kind == INDIRECT_CALL) {
        unsigned at = ((i->address >> 2) ^ core.history * 5) & 255;
        bool right = indirect[at].tag == i->address && indirect[at].target == next;
        indirect[at].tag = i->address;
        indirect[at].target = next;
        core.history = (core.history << 2 ^ (uint32_t)(next >> 4)) & 255;
        return right;
    }
    return true;
}

static void step(struct insn *i, uint64_t next)
{
    if (i->mark)
        g_array_append_val(marks, core.cycle);
    uint64_t start = core.cycle, from = start;
    unsigned before = core.slots;
    enum cause why = WORK;
#define WAIT_FOR(when, reason) do { uint64_t w_ = (when); if (w_ > start) { start = w_; why = (reason); } } while (0)

    /* fetch: an aligned pair a cycle into a short queue */
    bool given = core.branch_pair && i->address % 8 == 0;     /* the branch brought its target's first two */
    if (!given && (!core.second_half || i->address % 8 == 0)) {
        uint64_t room = core.starts[(core.position - QUEUE_SIZE) & 15];
        core.fetch = core.fetch + 1 > room ? core.fetch + 1 : room;
        if (i->address % 64 < 8 || !core.second_half) {
            if (!hit(&l1i, i->place)) {
                core.fetch += (stop_at || window) ? code_wait(i->place) : CODE_WAIT;
                code_misses++;
            }
        }
    }
    core.second_half = !given && i->address % 8 == 0;
    core.branch_pair = core.target_first;
    core.target_first = false;
    WAIT_FOR(core.fetch, QUEUE);

    bool vector_reader = i->vector || i->float_half;
    for (unsigned k = 0; k < i->n_read; k++) {
        unsigned r = i->reads[k];
        enum place place = i->read_place[k];
        WAIT_FOR(core.ready[r][place], core.missed[r] ? MISS : place == ADDRESS ? ADDRESS_WAIT
                 : vector_reader ? SIMD : INTERLOCK);
    }
    /* A quick vector result doesn't overtake a slow one on its way to the same register. */
    for (unsigned k = 0; k < i->n_write; k++)
        if (i->writes[k] >= 32 && i->writes[k] < 64 && core.ready[i->writes[k]][V_OTHER] > start)
            WAIT_FOR(core.ready[i->writes[k]][V_OTHER] + 1 - delay[i->write_maker[k]][V_OTHER], SIMD);
    if (i->port || (i->vector == 2 && core.port_long))
        WAIT_FOR(core.port_free, PORT);
    if (i->memory && !i->store && last_has_memory) {
        /* Bytes that a store just wrote come a cycle later, and one more for each store they come from. */
        unsigned from_stores = 0;
        for (unsigned k = 0; k < 4; k++)
            if (core.stored[k].cycle + 3 > start && last_memory < core.stored[k].to && core.stored[k].from < last_memory + i->bytes)
                from_stores++;
        if (from_stores)
            WAIT_FOR(core.stored[(core.store_count - 1) & 3].cycle + 1 + from_stores, MISS);
    }
    if (start > core.cycle) {
        new_cycle(start);
        start = core.cycle;
    }
    if (core.slots >= 2 || ((i->alone || i->vector == 2) && core.slots) ||    /* a 128-bit one only starts first */
        (i->three && core.three) || (i->kind && core.branch) ||
        core.vector + (i->vector ? i->vector : i->float_half) > 2) {
        enum cause full = core.slots >= 2 ? WORK : UNIT;
        new_cycle(core.cycle + 1);
        if (full == UNIT && why == WORK)
            why = UNIT;
        start = core.cycle;
    }
    core.slots += i->alone ? 2 : 1;
    core.three |= i->three;
    core.branch |= i->kind != 0;
    core.vector += i->vector ? i->vector : i->float_half;
    if (i->slots_after)         /* a wide multiply holds back everything behind it */
        core.unit_free = start + i->slots_after + 1;

    unsigned extra = 0, across = 0;
    if (i->memory && last_has_memory) {
        /* A load that crosses 8 bytes, or 16 if it is wider, holds the port once more. A store has 16. */
        unsigned line = i->store || i->bytes > 8 ? 16 : 8;
        across = last_memory % line + i->bytes > (i->bytes > line ? i->bytes : line);
        if (!hit(&l1d, last_memory)) {
            data_misses++;
            bool far = !hit(&l2, last_memory);
            l2_misses += far;
            if (!i->store)
                extra = !far ? L2_WAIT : (stop_at || window) ? data_wait(last_memory) : RAM_WAIT;
        }
    }
    if (i->store && last_has_memory) {
        core.stored[core.store_count & 3].cycle = start;
        core.stored[core.store_count & 3].from = last_memory;
        core.stored[core.store_count++ & 3].to = last_memory + i->bytes;
    }
    if (i->port) {
        core.port_free = start + i->port + across;
        core.port_long = i->port + across > 1;
    }
    for (unsigned k = 0; k < i->n_write; k++) {
        unsigned r = i->writes[k], maker = i->write_maker[k];
        bool loaded = i->memory && maker != BASE;
        for (unsigned p = 0; p < PLACES; p++)
            core.ready[r][p] = start + delay[maker][p] + (loaded ? extra : 0);
        core.missed[r] = loaded && extra;
    }
    core.starts[core.position++ & 15] = start;

    if (i->kind) {
        bool taken = i->kind != CONDITIONAL || next != i->address + 4;
        if (!guessed(i, next, taken)) {
            wrong++;
            core.fetch = start + WRONG;
            core.second_half = false;
            core.btic_from = 0;
            i->lost += WRONG;
            i->by[GUESS] += WRONG;
        } else if (taken) {
            bool same = i->kind != INDIRECT && i->kind != INDIRECT_CALL && core.btic_from == i->address && core.btic_to == next;
            core.fetch += same ? 0 : TAKEN;
            if ((i->kind == INDIRECT || i->kind == INDIRECT_CALL) && core.fetch < start + VIA_REGISTER)
                core.fetch = start + VIA_REGISTER;
            core.target_first = same;
            core.second_half = false;
            if (next < i->address && i->kind <= CONDITIONAL) {  /* a branch forward leaves the kept target alone */
                core.btic_from = i->address;
                core.btic_to = next;
            }
        }
        taken_branches += taken;
    }
    i->cycles += start - from;
    if (start > from && before == 1) {      /* the instruction before started alone, because of this one */
        halves[why]++;
        i->halves[why]++;
    }
    uint64_t lost = start > from + 1 ? start - from - 1 : 0;
    totals[why] += lost;
    i->lost += lost;
    i->by[why] += lost;
    i->runs++;
    executed++;
}

static void on_exit_(qemu_plugin_id_t id, void *user);

static void on_memory(unsigned cpu, qemu_plugin_meminfo_t info, uint64_t address, void *user)
{
    (void)user;
    if (window && (cpu || boundaries != 1))
        return;
    if (stop_at) {
        struct qemu_plugin_hwaddr *where = qemu_plugin_get_hwaddr(info, address);
        if (cpu || (where && qemu_plugin_hwaddr_is_io(where)))
            return;
    }
    if (!last_has_memory)
        last_memory = address;
    last_has_memory = true;
}

static void on_insn(unsigned cpu, void *user)
{
    struct insn *now = user;
    if (cpu || stopped)
        return;
    if (window) {
        if (now->mark) {
            /* The next address settles the previous instruction, even at the end. */
            if (last)
                step(last, now->address);
            last = NULL;
            ++boundaries;
            return;
        }
        if (boundaries != 1)
            return;
    }
    if (now->step && !steps[now->step].cycle) {
        steps[now->step].cycle = core.cycle;
        steps[now->step].executed = executed;
    }
    if (stop_at && now->address == stop_at) {
        on_exit_(0, NULL);
        stopped = true;
        return;
    }
    if (last)
        step(last, now->address);
    last = now;
    last_has_memory = false;
}

static uint64_t placed(uint64_t address)
{
    unsigned low = 0, high = n_moved;
    while (low < high) {
        unsigned middle = (low + high) / 2;
        if (moved[middle].to <= address)
            low = middle + 1;
        else
            high = middle;
    }
    return low < n_moved && moved[low].from <= address ? address + moved[low].add : address;
}

static void on_block(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    (void)id;
    for (size_t n = 0; n < qemu_plugin_tb_n_insns(tb); n++) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, n);
        uint64_t address = qemu_plugin_insn_vaddr(insn);
        uint32_t w = 0;
#if QEMU_PLUGIN_VERSION < 3
        memcpy(&w, qemu_plugin_insn_data(insn), sizeof(w));
#else
        qemu_plugin_insn_data(insn, &w, sizeof(w));
#endif
        struct insn *i = g_hash_table_lookup(lines, &address);
        /* An emulator writes new code over old. Blocks made from the old keep theirs. */
        if (!i || i->word != w) {
            if (i)
                g_ptr_array_add(replaced, i);
            i = decode(address, w);
            i->word = w;
            i->place = placed(address);
            for (unsigned k = 1; k <= n_steps && !i->step; k++)
                if (steps[k].address == address)
                    i->step = (uint16_t)k;
            g_hash_table_replace(lines, &i->address, i);
        }
        qemu_plugin_register_vcpu_insn_exec_cb(insn, on_insn, QEMU_PLUGIN_CB_NO_REGS, i);
        qemu_plugin_register_vcpu_mem_cb(insn, on_memory, QEMU_PLUGIN_CB_NO_REGS, QEMU_PLUGIN_MEM_RW, NULL);
    }
}

static void write_line(FILE *f, const struct insn *i)
{
    int most = 1;
    for (int c = 2; c < CAUSES; c++)
        if (2 * i->by[c] + i->halves[c] > 2 * i->by[most] + i->halves[most])
            most = c;
    if (i->runs)
        fprintf(f, "%" PRIx64 " %" PRIu64 " %" PRIu64 " %" PRIu64 " %s\n", i->address, i->runs, i->cycles, i->lost,
                i->by[most] + i->halves[most] ? cause_names[most] : "-");
}

static void on_exit_(qemu_plugin_id_t id, void *user)
{
    (void)id; (void)user;
    if (stopped)
        return;
    if (window && (boundaries != 2 || !executed)) {
        fprintf(stderr, "cycles: expected two markers with instructions between them\n");
        return;
    }
    g_autofree char *json = g_strconcat(out_name, ".json", NULL), *text = g_strconcat(out_name, ".lines", NULL);
    FILE *f = fopen(json, "w");
    if (!f)
        return;
    fprintf(f, "{\"cycles\":%" PRIu64 ",\"instructions\":%" PRIu64 ",\"taken\":%" PRIu64 ",\"wrong_guesses\":%" PRIu64
            ",\"l1d_misses\":%" PRIu64 ",\"l1i_misses\":%" PRIu64 ",\"l2_misses\":%" PRIu64, core.cycle, executed,
            taken_branches, wrong, data_misses, code_misses, l2_misses);
    for (int c = 1; c < CAUSES; c++)
        fprintf(f, ",\"%s\":%" PRIu64, cause_names[c], totals[c]);
    for (int c = 1; c < CAUSES; c++)
        fprintf(f, ",\"alone_%s\":%" PRIu64, cause_names[c], halves[c]);
    if (window)
        fprintf(f, ",\"window_markers\":%u", boundaries);
    if (stop_at || window)
        fprintf(f, ",\"code_far\":%" PRIu64 ",\"code_next\":%" PRIu64 ",\"data_far\":%" PRIu64 ",\"data_next\":%" PRIu64,
                code_far, code_next, data_far, data_next);
    if (stop_at) {
        fputs(",\"steps\":[", f);
        for (unsigned k = 1; k <= n_steps; k++)
            fprintf(f, "%s[%" PRIu64 ",%" PRIu64 ",%" PRIu64 "]", k > 1 ? "," : "", steps[k].address, steps[k].cycle, steps[k].executed);
        fputs("]", f);
    }
    fputs("}\n", f);
    fclose(f);
    g_autofree char *maps = g_strconcat(out_name, ".maps", NULL), *now = NULL;
    gsize size;
    if (g_file_get_contents("/proc/self/maps", &now, &size, NULL))
        g_file_set_contents(maps, now, (gssize)size, NULL);
    if (marks->len) {
        g_autofree char *at = g_strconcat(out_name, ".marks", NULL);
        f = fopen(at, "w");
        for (unsigned m = 0; f && m < marks->len; m++)
            fprintf(f, "%" PRIu64 "\n", g_array_index(marks, uint64_t, m));
        if (f)
            fclose(f);
    }
    f = fopen(text, "w");
    if (!f)
        return;
    GHashTableIter it;
    gpointer value;
    g_hash_table_iter_init(&it, lines);
    while (g_hash_table_iter_next(&it, NULL, &value))
        write_line(f, value);
    for (unsigned n = 0; n < replaced->len; n++)
        write_line(f, g_ptr_array_index(replaced, n));
    fclose(f);
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info, int argc, char **argv)
{
    (void)info;
    for (int a = 0; a < argc; a++) {
        if (g_str_has_prefix(argv[a], "out="))
            out_name = g_strdup(argv[a] + 4);
        if (!strcmp(argv[a], "window=on"))
            window = true;
        if (g_str_has_prefix(argv[a], "stop="))
            stop_at = g_ascii_strtoull(argv[a] + 5, NULL, 16);
        if (g_str_has_prefix(argv[a], "at="))
            for (char *p = argv[a] + 3; *p && n_steps < G_N_ELEMENTS(steps) - 1; p += *p == '+')
                steps[++n_steps].address = g_ascii_strtoull(p, &p, 16);
        if (g_str_has_prefix(argv[a], "map=")) {
            FILE *f = fopen(argv[a] + 4, "r");
            uint64_t from, to, new;
            while (f && fscanf(f, "%" SCNx64 " %" SCNx64 " %" SCNx64, &from, &to, &new) == 3) {
                moved = g_renew(typeof(*moved), moved, n_moved + 1);
                moved[n_moved].from = from;
                moved[n_moved].to = to;
                moved[n_moved++].add = new - from;
            }
            if (!f)
                return -1;
            fclose(f);
        }
    }
    if (!out_name || (window && (stop_at || info->system_emulation)))
        return -1;
    struct cache *caches[] = { &l1d, &l1i, &l2 };
    for (unsigned c = 0; c < 3; c++) {
        caches[c]->tag = g_new0(uint64_t, caches[c]->sets * caches[c]->ways);
        caches[c]->age = g_new0(uint64_t, caches[c]->sets * caches[c]->ways);
    }
    memset(guesses, 1, sizeof(guesses));
    marks = g_array_new(false, false, sizeof(uint64_t));
    lines = g_hash_table_new(g_int64_hash, g_int64_equal);
    replaced = g_ptr_array_new();
    qemu_plugin_register_vcpu_tb_trans_cb(id, on_block);
    qemu_plugin_register_atexit_cb(id, on_exit_, NULL);
    return 0;
}
