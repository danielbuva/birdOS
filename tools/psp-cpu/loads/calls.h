// SPDX-License-Identifier: GPL-2.0-or-later
// Expand to 256 distinct short targets. Perform a PSP kernel query on each
// visit and consume its result. Indirect order changes between pictures.
#define ROW(m,r) m(r,0) m(r,1) m(r,2) m(r,3) m(r,4) m(r,5) m(r,6) m(r,7) \
                 m(r,8) m(r,9) m(r,a) m(r,b) m(r,c) m(r,d) m(r,e) m(r,f)
#define ALL(m) ROW(m,0) ROW(m,1) ROW(m,2) ROW(m,3) ROW(m,4) ROW(m,5) ROW(m,6) ROW(m,7) \
               ROW(m,8) ROW(m,9) ROW(m,a) ROW(m,b) ROW(m,c) ROW(m,d) ROW(m,e) ROW(m,f)
#define GEN(r,c) static __attribute__((noinline)) unsigned fn##r##c(unsigned x) { \
    const unsigned i = 0x##r##c; \
    unsigned v = (i & 1) ? sceKernelGetThreadCurrentPriority() : sceKernelGetThreadId(); \
    return (x + v + i) * (3u + 2u * i) ^ (x >> (1 + (i & 15))); \
}
ALL(GEN)
#define PTR(r,c) fn##r##c,
static unsigned (*const targets[])(unsigned) = { ALL(PTR) };

static unsigned step(unsigned frame) {
    unsigned x = frame + 1;
    for (unsigned i = 0; i < 2048; i++)
        x = targets[(i * (2*frame + 17) + frame) & 255](x);
    return x;
}
