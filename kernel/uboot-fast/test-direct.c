// SPDX-License-Identifier: GPL-2.0+
// QEMU virt entry stub. Link calls against the candidate at CONFIG_TEXT_BASE.
// No SPL, disk access, relocation, board setup or Linux payload in this stub.
typedef unsigned long ulong;
typedef unsigned char uint8_t;
#define IH_COMP_LZ4 5
#define IH_TYPE_KERNEL 2
#define EINVAL 22
#define false 0
#define debug(...) ((void)0)
#define puts(...) ((void)0)
#define printf(...) ((void)0)
#define map_sysmem(addr, len) ((void *)(addr))
#define unmap_sysmem(ptr) ((void)(ptr))
#ifdef ONE_COPY
#define INPUT 0x40200000
#define OUTPUT 0x44000000
extern void *memmove(void *, const void *, ulong);
#else
#define INPUT 0x44000000
#define OUTPUT 0x40200000
#define memmove(...) return -1
#endif
#ifdef WIDE
#define LIMIT 0x3e00000
#else
#define LIMIT 17563981
#endif
#if defined(ONE_COPY) && !defined(WIDE)
#define CAPACITY (LIMIT * 10)
#else
#define CAPACITY 0x3e00000
#endif

extern int image_decomp_type(const uint8_t *, ulong);
extern int ulz4fn(const void *, ulong, void *, ulong *);
extern int booti_setup(ulong, ulong *, ulong *, int);
static struct { ulong ram_base, ram_top; } ram = {0x40000000, 0x60000000};
#define gd (&ram)

#define env_get_ulong(name, base, fallback) \
    (!__builtin_strcmp(name, "kernel_comp_addr_r") ? OUTPUT : \
     !__builtin_strcmp(name, "kernel_comp_size") ? LIMIT : (fallback))

// Dispatch to the linked LZ4 decoder without U-Boot's hardware console.
static ulong decoded, ticks, placed;

static inline ulong counter(void)
{
    ulong value;
    asm volatile("isb; mrs %0, cntvct_el0" : "=r"(value) :: "memory");
    return value;
}

// QEMU virt's PL011, used only by this guest after the MMU is off again.
// With -icount shift=0, one guest instruction advances the clock by 1 ns.
static void emit(const char *name, ulong elapsed)
{
    volatile unsigned int *uart = (void *)0x09000000;
    ulong hz;
    asm volatile("mrs %0, cntfrq_el0" : "=r"(hz));
    for (const char *s = name; *s; ++s)
        *uart = *s;
    for (int i = 0; i < 2; ++i) {
        ulong value = i ? hz : elapsed;
        for (int shift = 60; shift >= 0; shift -= 4)
            *uart = "0123456789abcdef"[(value >> shift) & 15];
        *uart = i ? '\n' : ' ';
    }
}

void report(void)
{
    emit("bird-lz4 ", ticks);
    emit("bird-placement ", placed);
}

static int image_decomp(int type, ulong load, ulong addr, int kind, void *out,
                        void *in, ulong len, unsigned int capacity, ulong *end)
{
    if (type != IH_COMP_LZ4 || len != LIMIT || (ulong)out != OUTPUT ||
        (ulong)in != INPUT || capacity != CAPACITY)
        return -1;
    decoded = capacity;
    ulong start = counter();
    int ret = ulz4fn(in, len, out, &decoded);
    placed = counter();
    ticks = placed - start;
    *end = decoded;
    return ret;
}

int place(void)
{
    int ctype, ret;
    ulong ld = INPUT, dest, dest_end, comp_len, decomp_len, image_size, relocated_addr;
    uint8_t *temp;
    volatile ulong *guard = (void *)0x47e00000;
    *guard = 0xabcdef12;
    // Extracted from the same cmd/booti.c as the candidate. The one-copy
    // variants also exercise the linked U-Boot memmove.
#include "placement.inc"
    // Include booti_setup and any moves, exclude the reference comparison.
    placed = counter() - placed;
    if (*guard != 0xabcdef12 || relocated_addr != 0x40200000 ||
        !decoded || decoded > image_size || image_size > 0x3e00000)
        return -1;
    // The host loads the reference Image and its length at 0x56000000.
    const ulong *reference = (const ulong *)0x56000000;
    const uint8_t *expected = (const uint8_t *)(reference + 1);
    if (*reference != decoded)
        return -1;
    for (ulong i = 0; i < decoded; ++i)
        if (((uint8_t *)ld)[i] != expected[i])
            return -1;
    return 0;
}

// QEMU enters at EL1 with x0 = DTB and the MMU off. Map the guest RAM
// as normal, uncached memory for U-Boot's unaligned LZ4 reads. Leave
// translation off again for the ARM64 Linux entry protocol.
asm(".section .text.entry, \"ax\"\n"
    ".global entry\nentry:\n"
    "mov x19, x0\n"
    "mov x1, #0x40100000\n"
    "mov sp, x1\n"
    "msr ttbr0_el1, x1\n"
    "mov x2, #0x40000000\n orr x2, x2, #0x400\n orr x2, x2, #1\n"
    "str x2, [x1, #8]\n"
    "mov x2, #0x44\n msr mair_el1, x2\n"
    "ldr x2, =0x80990019\n msr tcr_el1, x2\n"
    "dsb sy\n tlbi vmalle1\n dsb sy\n isb\n"
    "mrs x20, sctlr_el1\n orr x2, x20, #1\n msr sctlr_el1, x2\n isb\n"
    "bl place\n"
    "cbnz w0, 1f\n"
    "dsb sy\n msr sctlr_el1, x20\n isb\n ic iallu\n dsb sy\n isb\n"
    "bl report\n"
    "mov x0, x19\n mov x1, xzr\n mov x2, xzr\n mov x3, xzr\n"
    "mov x4, #0x40200000\n br x4\n"
    "1: wfe\n b 1b\n .ltorg\n"
    ".previous\n");
