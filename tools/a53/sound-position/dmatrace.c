/* On the unit: dmatrace OUT SECONDS CPU   Reads only. The two registers of the sound's DMA channel, in turn, as fast as it goes (FIFO 90): every period end with 200 readings before and 1500 after it, each with its time (cntvct). */
#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>
static inline uint64_t tick(void) { uint64_t v; __asm__ volatile("isb; mrs %0, cntvct_el0" : "=r"(v)); return v; }
struct s { uint32_t t, lli, u, cnt; };
#define N 4096
static struct s h[N];
int main(int c, char **v) {
    int m = open("/dev/mem", O_RDONLY | O_SYNC), ch = -1; volatile const uint32_t *r = mmap(0, 4096, PROT_READ, MAP_SHARED, m, 0x03002000); if (r == MAP_FAILED) return 1;
    for (int k = 0; k < 16; k++) if (r[(0x100 + k * 0x40) / 4] && (r[(0x114 + k * 0x40) / 4] & 0xfffff000) == 0x05096000) ch = k;
    if (ch < 0) return 2;
    volatile const uint32_t *p = r + (0x100 + ch * 0x40) / 4; FILE *o = fopen(v[1], "w"); mlockall(MCL_CURRENT); cpu_set_t q; CPU_ZERO(&q); CPU_SET(atoi(v[3]), &q); sched_setaffinity(0, sizeof q, &q); struct sched_param sp = { .sched_priority = 90 }; sched_setscheduler(0, SCHED_FIFO, &sp);
    uint64_t f; __asm__("mrs %0, cntfrq_el0" : "=r"(f)); uint64_t end = tick() + f * atoi(v[2]); unsigned long n = 0, at = 0; uint32_t pc = 0;
    for (;;) {
        struct s *x = &h[n % N]; uint64_t t = tick(); x->t = t; x->lli = p[2]; x->u = tick(); x->cnt = p[6]; if (!at && n > 300 && x->cnt > pc) at = n; pc = x->cnt; n++;
        if (at && n == at + 1500) { for (unsigned long i = at - 200; i < n; i++) fwrite(&h[i % N], sizeof *h, 1, o); at = 0; n = 0; pc = 0; }   /* after writing it starts afresh */
        if (t > end) break;
    }
    fclose(o); printf("clock %lu\n", (unsigned long)f); return 0;
}
