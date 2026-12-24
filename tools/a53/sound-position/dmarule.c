/* On the unit: dmarule SECONDS CPU RULE   Reads only, as the kernel's readl does (load, then barrier). RULE 0 as now, 1 upstream (address again after the count), 2 upstream and then up to 1 us more while the count is full.
 * Counts answers whose position is behind the one before within the same turn round the buffer. The interrupt of the period is not needed: the loop meets every period end. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
static inline uint64_t tick(void) { uint64_t v; __asm__ volatile("isb; mrs %0, cntvct_el0" : "=r"(v)); return v; }
static inline uint32_t rd(volatile const uint32_t *p) { uint32_t v; __asm__ volatile("ldr %w0, [%1]; dmb oshld" : "=r"(v) : "r"(p) : "memory"); return v; }
int main(int c, char **v) {
    int m = open("/dev/mem", O_RDONLY | O_SYNC), ch = -1, rule = atoi(v[3]); volatile const uint32_t *r = mmap(0, 4096, PROT_READ, MAP_SHARED, m, 0x03002000); if (r == MAP_FAILED) return 1;
    for (int k = 0; k < 16; k++) if (r[(0x100 + k * 0x40) / 4] && (r[(0x114 + k * 0x40) / 4] & 0xfffff000) == 0x05096000) ch = k;
    if (ch < 0) return 2;
    volatile const uint32_t *p = r + (0x100 + ch * 0x40) / 4; cpu_set_t q; CPU_ZERO(&q); CPU_SET(atoi(v[2]), &q); sched_setaffinity(0, sizeof q, &q);
    uint64_t f; __asm__("mrs %0, cntfrq_el0" : "=r"(f)); uint64_t end = tick() + f * atoi(v[1]); unsigned long n = 0, back = 0, per = 0, again = 0, waited = 0, kinds[3] = {0}; uint32_t pl = 0, pc = 0;
    while (tick() < end) for (int i = 0; i < 1000; i++) {
        uint32_t l, k; do { l = rd(p + 2); k = rd(p + 6); if (!rule) break; if (l == rd(p + 2)) { if (rule == 2 && k == 8192) { uint64_t t = tick(); while (l == rd(p + 2) && tick() - t < 24) { } if (l != rd(p + 2)) { waited++; continue; } } break; } again++; } while (1);
        n++; if (l != pl) per++; else if (k > pc) { back++; kinds[k == 8192 ? 0 : k == 8064 ? 1 : 2]++; } pl = l; pc = k;
    }
    printf("rule %d: %lu answers over %lu periods, %lu too far back (count full %lu, 8064 %lu, other %lu); address had moved %lu times, moved during the 1 us %lu times\n", rule, n, per, back, kinds[0], kinds[1], kinds[2], again, waited); return 0;
}
