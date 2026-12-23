// SPDX-License-Identifier: GPL-2.0-or-later
// Unicorn hook bodies for the long AArch64 runs. No guest reads or writes.
// The host supplies the addresses of the hooks and code ranges with ctypes.
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

struct point {
    uint32_t from, to;
    uint64_t n, loads[6]; // SRAM read/write, DRAM read/write, device read/write
};

struct recorder {
    struct point current, *events;
    uint64_t length, capacity, base, end, alias, copy, size;
    uint32_t *hits, *owners;
    uint32_t bad;
};

static void save(struct recorder *r, uint32_t dest) {
    if (r->length == r->capacity) {
        uint64_t cap = r->capacity ? r->capacity * 2 : 1024;
        struct point *next = realloc(r->events, cap * sizeof(*next));
        if (!next) {
            r->bad = 1;
            return;
        }
        r->events = next;
        r->capacity = cap;
    }
    r->current.to = dest;
    r->events[r->length++] = r->current;
}

// Independent counter. No transfer detection, memory hooks or lookup table.
void count_only(void *cpu, uint64_t pc, uint32_t bytes, struct recorder *r) {
    r->current.n++;
}

void visit(void *cpu, uint64_t pc, uint32_t bytes, struct recorder *r) {
    uint64_t addr = pc;
    if (r->size && pc >= r->alias && pc - r->alias < r->size)
        addr = pc - r->alias + r->copy;
    if (addr < r->base || addr >= r->end || (addr & 3) || bytes != 4) {
        r->bad = 2;
        return;
    }
    size_t idx = (addr - r->base) >> 2;
    uint32_t owner = r->owners[idx];
    if (!owner)
        r->bad = 3;
    // Bit 31 marks a call/return/register branch, even inside one function.
    if (r->current.n && r->current.to != (owner & 0x7fffffff))
        save(r, pc);
    r->hits[idx]++;
    r->current.from = pc;
    r->current.to = owner;
    r->current.n++;
}

void data_access(void *cpu, int type, uint64_t addr, int bytes, int64_t value, struct recorder *r) {
    int region;
    if (addr >= 0x20000 && addr + bytes <= 0x60000)
        region = 0;
    else if (addr >= 0x40000000 && addr + bytes <= 0x140000000ull)
        region = 2;
    else if (addr >= 0x01000000 && addr + bytes <= 0x0a000000)
        region = 4;
    else {
        r->bad = 4;
        return;
    }
    // UC_MEM_READ=16 and UC_MEM_WRITE=17, checked before hook installation.
    r->current.loads[region + (type == 17)]++;
}

void release_events(struct recorder *r) {
    free(r->events);
    r->events = NULL;
    r->length = r->capacity = 0;
}

// A fixed number of Unicorn code hooks keeps the cost independent of the
// number of privileged register sites in an image. Keep the PC as executed
// and also pass the corresponding linked address after relocation.
struct filter {
    uint64_t base, end, alias, copy, size;
    uint8_t *selected;
    void (*notify)(uint64_t, uint64_t);
};

void dispatch(void *cpu, uint64_t pc, uint32_t bytes, struct filter *f) {
    uint64_t addr = pc;
    if (f->size && pc >= f->alias && pc - f->alias < f->size)
        addr = pc - f->alias + f->copy;
    if (addr < f->base || addr >= f->end || (addr & 3) || bytes != 4 ||
        f->selected[(addr - f->base) >> 2])
        f->notify(pc, addr);
}
