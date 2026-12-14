// SPDX-License-Identifier: GPL-2.0+
// QEMU virt only. Call the exact linked diagnostic across relocation.
// The read sequence is synthetic. No MMC, board setup or Linux entry.
typedef unsigned long ulong;
typedef unsigned char u8;

extern void early_tick(int);
#ifdef EARLY_ICACHE
extern void icache_enable(void);
extern void icache_disable(void);
extern void invalidate_icache_all(void);

static ulong control(void)
{
    ulong el, value;
    asm volatile ("mrs %0, CurrentEL" : "=r"(el));
    if (el == 8)
        asm volatile ("mrs %0, sctlr_el2" : "=r"(value));
    else
        asm volatile ("mrs %0, sctlr_el1" : "=r"(value));
    return value;
}
#endif
#ifdef INIT_DETAIL
extern void early_detail(int);
#endif
extern void relocate_code(ulong);
extern void bird_tick(int);
extern void bird_detail(int);
extern void bird_tick_file(ulong);
extern void bird_read_begin(void);
extern void bird_read_end(ulong);
extern int bird_ticks_fdt(void *);
extern int fdt_open_into(const void *, void *, int);
extern int fdt_path_offset(const void *, const char *);
extern const u8 *fdt_getprop(const void *, int, const char *, int *);

static void put(char c)
{
    *(volatile unsigned *)0x09000000 = c;
}

static void text(const char *p)
{
    while (*p) put(*p++);
}

static int dump(void *tree, int chosen, const char *key, int expected)
{
    int n;
    const u8 *value = fdt_getprop(tree, chosen, key, &n);
    if (!value || n != expected) return -1;
    text(key);
    put(' ');
    for (int i = 0; i < n; ++i) {
        put("0123456789abcdef"[value[i] >> 4]);
        put("0123456789abcdef"[value[i] & 15]);
    }
    put('\n');
    return 0;
}

static void read_blocks(ulong bytes)
{
    bird_read_begin();
    asm volatile (".rept 32; nop; .endr" ::: "memory");
    bird_read_end(bytes);
}

int check(void)
{
    const ulong lengths[] = {318, 10209151, 445154, 49090};
    void *tree = (void *)0x43000000;

    early_tick(0);
#ifdef EARLY_ICACHE
    ulong before = control();
    if (before & 0x1005) return -1; // I, C and M must start clear
    icache_enable();
    if (control() != (before | 0x1000)) return -1;
#endif
#ifdef INIT_DETAIL
    for (int i = 19; i < 27; ++i) early_detail(i);
#endif
#ifdef EARLY_ICACHE
    icache_disable();
    invalidate_icache_all();
    if (control() != before) return -1;
#endif
    early_tick(1);
    relocate_code(0x4b000000);
    asm volatile ("dsb sy; ic iallu; dsb sy; isb" ::: "memory");
    bird_tick(2);
#ifdef INIT_DETAIL
    for (int i = 27; i < 33; ++i) bird_detail(i);
#endif
    bird_detail(0);
    read_blocks(512); // enumeration outside getfile must be excluded
    bird_detail(1);
#ifdef INIT_DETAIL
    bird_detail(33);
    bird_detail(34);
#endif
    bird_tick(3);
    for (int i = 0; i < 4; ++i) {
        bird_detail(3);
        for (int j = 0; j < i; ++j) read_blocks(512);
        read_blocks((lengths[i] + 511) & ~511UL);
        bird_tick_file(lengths[i]);
        read_blocks(512); // between files must also be excluded
    }
    bird_tick(9);
    bird_detail(2);
    bird_tick(10);
    bird_tick(11);
    if (fdt_open_into((void *)0x42000000, tree, 49090 + 0x3000) ||
        bird_ticks_fdt(tree)) return -1;
    int chosen = fdt_path_offset(tree, "/chosen");
    return chosen < 0 ||
           dump(tree, chosen, "bird,boot-ticks", 112) ||
           dump(tree, chosen, "bird,boot-file-bytes", 40) ||
#ifdef INIT_DETAIL
           dump(tree, chosen, "bird,boot-detail", 280);
#else
           dump(tree, chosen, "bird,boot-detail", 152);
#endif
}

asm(".section .text.entry, \"ax\"\n"
    ".global entry\nentry:\n"
    "mov x1, #0x40100000\n mov sp, x1\n"
    "bl check\n"
    "movz x0, #0x8400, lsl #16\n movk x0, #8\n"
#ifdef EARLY_ICACHE
    "smc #0\n" // virt with virtualization=on starts at EL2
#else
    "hvc #0\n"
#endif
    "1: wfe\n b 1b\n .previous\n");
