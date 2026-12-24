/* Read-only look at the AXP717's power key and switch-on registers over /dev/i2c-0.
 * Each read is one I2C transfer: the register number out, one byte in.
 * No data byte is ever sent, so nothing on the chip can change. */
/* Build: clang --target=aarch64-linux-gnu -O2 -ffreestanding -nostdlib -static -fuse-ld=lld */
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32; typedef long l;
struct msg { u16 addr, flags, len; u8 *buf; };
struct rdwr { struct msg *msgs; u32 n; };
static l sys(l n, l a, l b, l c, l d)
{
    register l x8 asm("x8") = n; register l x0 asm("x0") = a; register l x1 asm("x1") = b;
    register l x2 asm("x2") = c; register l x3 asm("x3") = d;
    asm volatile("svc 0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3) : "memory");
    return x0;
}
static void put(const char *s) { l n = 0; while (s[n]) n++; sys(64, 1, (l)s, n, 0); }
static void hex(u32 v)
{
    char o[5] = "0x00"; const char *h = "0123456789abcdef";
    o[2] = h[v >> 4 & 15]; o[3] = h[v & 15]; put(o);
}
void _start(void)
{
    static const u8 regs[] = { 0x20, 0x21, 0x22, 0x24, 0x25, 0x26, 0x27,
        0x2b, 0x2c, 0x2d, 0x2e, 0x2f };
    static const char *const hold[] = { "128 ms", "512 ms", "1 s", "2 s" };
    static const char *const off[] = { "4 s", "6 s", "8 s", "10 s" };
    l fd = sys(56, -100, (l)"/dev/i2c-0", 2, 0); /* O_RDWR, needed by I2C_RDWR */
    if (fd < 0) { put("cannot open /dev/i2c-0\n"); sys(93, 1, 0, 0, 0); }
    for (u32 i = 0; i < sizeof regs; i++) {
        u8 reg = regs[i], value = 0;
        struct msg m[2] = { { 0x34, 0, 1, &reg }, { 0x34, 1, 1, &value } };
        struct rdwr r = { m, 2 };
        l got = sys(29, fd, 0x0707, (l)&r, 0);
        put("reg "); hex(reg);
        if (got != 2) { put(" read failed\n"); continue; }
        put(" = "); hex(value);
        if (reg == 0x26) {
            put("  hold to start "); put(hold[value & 3]);
            put(", hold to cut power "); put(off[value >> 2 & 3]);
        }
        if (reg == 0x24)
            put(value & 4 ? "  checks PWROK for 128 ms" : "  no PWROK check");
        if (reg >= 0x2b && reg <= 0x2f) { /* two bits for each rail: its turn 0 to 2, 3 is off */
            static const char *const rail[] = { "DCDC", "ALDO", "BLDO", "CLDO" };
            if (reg == 0x2f) {
                put(value & 0x20 ? "  fast switch-on" : "  no fast switch-on");
                put(value & 0x10 ? ", fast wake" : ", no fast wake");
            }
            for (u32 n = 0; n < (reg == 0x2f ? 1 : 4); n++) {
                char o[] = "1 turn 0"; u32 turn = value >> (2 * n) & 3;
                o[0] = '1' + n; o[7] = '0' + turn;
                put("  "); put(reg == 0x2f ? "CPUSLDO" : rail[reg - 0x2b]);
                if (turn == 3) { o[1] = 0; put(o); put(" off"); } else put(o);
            }
        }
        put("\n");
    }
    sys(93, 0, 0, 0, 0);
    __builtin_unreachable();
}
