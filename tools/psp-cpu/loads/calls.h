// SPDX-License-Identifier: GPL-2.0-or-later
// Expand to 256, 1,024 or 8,192 distinct short targets. Perform a PSP kernel query on each
// visit and consume its result. Indirect order changes between pictures.
#define ROW(m,r) m(r,0) m(r,1) m(r,2) m(r,3) m(r,4) m(r,5) m(r,6) m(r,7) \
                 m(r,8) m(r,9) m(r,a) m(r,b) m(r,c) m(r,d) m(r,e) m(r,f)
#define BANK(m,s) ROW(m,s##0) ROW(m,s##1) ROW(m,s##2) ROW(m,s##3) \
                  ROW(m,s##4) ROW(m,s##5) ROW(m,s##6) ROW(m,s##7) \
                  ROW(m,s##8) ROW(m,s##9) ROW(m,s##a) ROW(m,s##b) \
                  ROW(m,s##c) ROW(m,s##d) ROW(m,s##e) ROW(m,s##f)
#ifdef SPREAD_CALLS
#define GROUP(m,s) BANK(m,s##0) BANK(m,s##1) BANK(m,s##2) BANK(m,s##3) \
                   BANK(m,s##4) BANK(m,s##5) BANK(m,s##6) BANK(m,s##7) \
                   BANK(m,s##8) BANK(m,s##9) BANK(m,s##a) BANK(m,s##b) \
                   BANK(m,s##c) BANK(m,s##d) BANK(m,s##e) BANK(m,s##f)
#define ALL(m) GROUP(m,0) GROUP(m,1)
#elif defined(WIDE_CALLS)
#define ALL(m) BANK(m,0) BANK(m,1) BANK(m,2) BANK(m,3)
#else
#define ALL(m) BANK(m,)
#endif
#define GEN(r,c) static __attribute__((noinline)) unsigned fn##r##c(unsigned x) { \
    const unsigned i = 0x##r##c; \
    unsigned v = (i & 1) ? sceKernelGetThreadCurrentPriority() : sceKernelGetThreadId(); \
    return (x + v + i) * (3u + 2u * i) ^ (x >> (1 + (i & 15))); \
}
ALL(GEN)
#define PTR(r,c) fn##r##c,
static unsigned (*const targets[])(unsigned) = { ALL(PTR) };

#ifdef LATE_CALLS
// Compile a second indirect call site after translating the first 6,144
// functions. It has the same target order as the last quarter of SPREAD.
static __attribute__((noinline)) unsigned last_quarter(unsigned epoch, unsigned x) {
    enum { mask = sizeof(targets) / sizeof(targets[0]) - 1 };
    for (unsigned i = 6144; i < 8192; ++i)
        x = targets[(i * (2*epoch + 17) + epoch) & mask](x);
    return x;
}
#endif

static unsigned step(unsigned frame) {
    enum { mask = sizeof(targets) / sizeof(targets[0]) - 1 };
#ifdef RECOMPILE
    // On picture 9, force the JIT to discard a subset of translated blocks.
    // Index zero can be last in the text section. Start in the middle
    // of the function table, without rewriting any guest instructions.
    if (frame == 8)
        sceKernelIcacheInvalidateRange(targets[mask / 2], 4096);
#endif
    unsigned x = frame + 1;
#ifdef SPREAD_CALLS
    // One permutation over four pictures. Every odd stride is coprime
    // with 8192. Change the permutation after each complete traversal.
    const unsigned epoch = frame >> 2;
    const unsigned first = (frame & 3) * 2048;
#ifdef LATE_CALLS
    if (first == 6144)
        return last_quarter(epoch, x);
#endif
    for (unsigned i = first; i < first + 2048; i++)
        x = targets[(i * (2*epoch + 17) + epoch) & mask](x);
#else
    for (unsigned i = 0; i < 2048; i++)
        x = targets[(i * (2*frame + 17) + frame) & mask](x);
#endif
    return x;
}
