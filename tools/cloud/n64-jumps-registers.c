// A cartridge that does nothing but play with the processor's control registers, by dice. What it sees goes into a sum and a ring
// in memory.
typedef unsigned u;
typedef volatile unsigned vu;
#define RING ((vu *)0xA0100000)
#define SUM (*(vu *)0xA00FF000)
#define AT (*(vu *)0xA00FF004)
#define INTS (*(vu *)0xA00FF008)
#define ROUNDS (*(vu *)0xA00FF00C)
#define R(n)                                                                                                                     \
    static inline u get##n(void) {                                                                                               \
        u v;                                                                                                                     \
        __asm__ volatile(".set push\n.set noreorder\nmfc0 %0,$" #n "\nnop\n.set pop" : "=r"(v));                                 \
        return v;                                                                                                                \
    }                                                                                                                            \
    static inline void set##n(u v) {                                                                                             \
        __asm__ volatile(".set push\n.set noreorder\nmtc0 %0,$" #n "\nnop\nnop\nnop\n.set pop" ::"r"(v) : "memory");             \
    }
// clang-format off
R(0) R(1) R(2) R(3) R(4) R(5) R(6) R(7) R(8) R(9) R(10) R(11) R(12) R(13) R(14) R(15) R(16) R(17) R(18) R(19) R(20) R(21)
R(25) R(26) R(28) R(29) R(30) R(31)
    // clang-format on
    static void say(u what, u v) {
    u s = SUM;
    s = (s ^ v ^ what << 24) * 0x9E3779B1u;
    s ^= s >> 15;
    SUM = s;
    u a = AT;
    RING[a * 2 & 0x3ffff] = what;
    RING[(a * 2 & 0x3ffff) + 1] = v;
    AT = a + 1;
}
static u dice = DICE;
static u roll(void) {
    dice ^= dice << 13;
    dice ^= dice >> 17;
    dice ^= dice << 5;
    return dice;
}
__attribute__((noinline)) static u in_slot(u x) {
    u v;
    __asm__ volatile(".set push\n.set noreorder\nbgez $0,1f\nmfc0 %0,$12\nnop\n1: addu %0,%0,%1\n.set pop" : "=r"(v) : "r"(x));
    return v;
}
__attribute__((noinline)) static float mul(float a, float b) { return a * b + 1.5f; }
void trap(u *saved) {
    u c = get13(), s = get12(), e = get14(), t = get9();
    (void)saved;
    say(1, c);
    say(2, s);
    say(3, e);
    say(4, t);
    INTS = INTS + 1;
    if ((c & 0x7c) == 0x20) set14(e + 4);
    else if (c & 0x7c) {
        say(5, get8());
        AT |= 0x80000000;
        for (;;);
    }
    if (c & 0x8000) set11(t + 3000 + (roll() & 0x3fff));
    if (c & 0x300) set13(0);
    if (c & 0x400) {
        vu *mi = (vu *)0xA4300000;
        u i = mi[2] & mi[3];
        say(6, i);
        if (i & 8) *(vu *)0xA4400010 = 0;
        if (i & 16) *(vu *)0xA4600010 = 2;
        if (i & 2) *(vu *)0xA4800018 = 0;
        if (i & 4) *(vu *)0xA450000C = 0;
        if (i & 1) *(vu *)0xA4040010 = 8;
        if (i & 32) mi[0] = 0x800;
    }
}
void start(void) {
    SUM = 1;
    AT = 0;
    INTS = 0;
    ROUNDS = 0;
    vu *mi = (vu *)0xA4300000;
    mi[3] = 0xAAA;
    vu *vi = (vu *)0xA4400000;
    static const u V[] = {0x3002, 0x200000,   320,        2,          0,          0x03E52239, 0x20D,
                          0xC15,  0x0C150C15, 0x006C02EC, 0x002501FF, 0x000E0204, 0x200,      0x400};
    for (int i = 0; i < 14; i++) vi[i] = V[i];
    vi[3] = 100;
    set11(get9() + 5000);
    set12(0x34008401);
    float f = 1.25f;
    for (;;) {
        u d = roll(), n = ROUNDS + 1;
        ROUNDS = n;
        switch (d & 31) {
        case 0:
        case 1:
        case 2:
        case 3:
        case 4: {
            u s = get12();
            set12(s & ~1);
            say(7, s);
            u x = SUM;
            for (u k = d >> 27; k--;) x += k * x;
            say(8, x);
            set12(s);
            break;
        }
        case 5:
        case 6: {
            u s = get12();
            set12(s & ~1);
            set12(s | 1);
            set12(s);
            break;
        }
        case 7: say(9, get9()); break;
        case 8: say(10, get1()); break;
        case 9:
            set12(0x34000001 | (d & 0xff00));
            say(11, get13());
            set12(0x34008401);
            break;
        case 10:
            set13(d & 0x300);
            say(12, get13());
            set12(0x34008701);
            say(13, get13());
            set12(0x34008401);
            break;
        case 11:
            set13(0x100);
            set12(0x34008401 | 0x100);
            say(14, get12());
            set12(0x34008401);
            set13(0);
            break;
        case 12:
            set12(0x34008403);
            say(15, get12());
            say(15, get9());
            set12(0x34008401);
            break;
        case 13:
            set12(0x34008405);
            say(16, get12());
            set12(0x34008401);
            break;
        case 14:
            set12(0x34080401 | d & 0x8000);
            say(17, get12());
            say(18, get7());
            say(18, get21());
            say(18, get25());
            say(18, get31());
            break;
        case 15: {
            u s = get12();
            set12(s & ~1);
            set14(d);
            say(19, get14());
            set12(s);
            break;
        }
        case 16:
            set2(d);
            set3(d >> 3);
            set5(d);
            set6(d >> 9 & 31);
            say(20, get2());
            say(20, get3());
            say(20, get5());
            say(20, get6());
            break;
        case 17:
            set4(d);
            set16(d);
            set17(d);
            set18(d);
            set19(d);
            say(21, get4());
            say(21, get16());
            say(21, get17());
            say(21, get18());
            say(21, get19());
            set16(0x7006e463);
            break;
        case 18:
            set26(d);
            set28(d);
            set29(d);
            set30(d);
            say(22, get26());
            say(22, get28());
            say(22, get29());
            say(22, get30());
            break;
        case 19:
            say(23, get15());
            say(23, get8());
            say(23, get20());
            say(23, get0());
            set0(d & 31);
            break;
        case 20: say(24, in_slot(d)); break;
        case 21: {
            u s = get12();
            set12(s & ~1);
            u a = get9();
            set9(a + (d >> 22));
            say(25, get9());
            set11(get9() + 4000);
            set12(s);
            break;
        }
        case 22: {
            set12(0x30008401);
            f = mul(f, .75f);
            set12(0x34008401);
            f = mul(f, .5f);
            say(26, *(u *)&f);
            // The odd registers are the upper halves of the even ones, or registers of their own.
            set12(0x30008401);
            __asm__ volatile(".set push\n.set oddspreg\nmtc1 %0,$f2\nmtc1 %1,$f3\nnop\nnop\n.set pop" ::"r"(d), "r"(~d) : "$f2");
            set12(0x34008401);
            u low, odd;
            __asm__ volatile(".set push\n.set oddspreg\nmfc1 %0,$f2\nmfc1 %1,$f3\nnop\nnop\nmtc1 %2,$f3\nnop\nnop\n.set pop"
                             : "=r"(low), "=r"(odd)
                             : "r"(d * 3));
            say(26, low);
            say(26, odd);
            set12(0x30008401);
            __asm__ volatile(".set push\n.set oddspreg\nmfc1 %0,$f3\nnop\nnop\n.set pop" : "=r"(odd));
            set12(0x34008401);
            say(26, odd);
            break;
        }
        case 23:
            mi[0] = 0x1000 >> 1 & 0;
            *(vu *)0xA4040010 = 0x10;
            say(27, mi[2] & 1);
            break;
        case 24: {
            u s = get12();
            set12(s & ~1);
            *(vu *)0xA4040010 = 0x10;
            say(28, get13());
            set12(s);
            say(29, get13());
            break;
        }
        case 25: {
            u a = get9();
            while (get9() - a < (d >> 20));
            say(30, get9());
            break;
        }
        case 26: __asm__ volatile("syscall"); break;
        case 27: vi[3] = d >> 8 & 0x1ff; break;
        default: {
            u s = get12();
            for (int k = 0; k < 20; k++) {
                set12(s & ~1);
                u t = get12();
                set12(t | 1);
                dice += t;
            }
            set12(s);
            say(31, dice);
        }
        }
    }
}
