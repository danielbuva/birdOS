// SPDX-License-Identifier: GPL-2.0-or-later
#include "probe.h"
#include "traffic.h"
#include <cstring>

// Two stand-ins for the main and Media Engine JITs. Each range has four
// entry points eight bytes apart, with one load and one return at each.
extern "C" void firstRange();
extern "C" void secondRange();
asm(".text\n.p2align 2\n.global firstRange\n.global secondRange\n"
    "firstRange:\n.rept 4\nldr xzr, [sp]\nret\n.endr\n"
    "secondRange:\n.rept 4\nldr xzr, [sp]\nret\n.endr\n");

static void publish(long base) {
    birdMark(1, base, base + 24, base + 32);
    birdMark(3, base + 8, base + 16);
}

static void visit(long base) {
    for (int n = 0; n < 32; n += 8)
        reinterpret_cast<void (*)()>(base + n)();
}

static unsigned char source[128], dest[128];

// Between successive entries to testSwap there are exactly four
// instructions, including one load and one branch with link.
extern "C" void swaps();
asm(".text\n.p2align 2\n.global testSwap\n.type testSwap, %function\n"
    "testSwap:\nret\n.size testSwap, .-testSwap\n"
    "swaps:\nstp x29, x30, [sp, #-16]!\n"
    "mov x1, #0x100\nmov x2, #512\nmov x3, #3\nbl testSwap\n"
    ".rept 16\neor x1, x1, #0x80\nldr xzr, [sp]\nbl testSwap\n.endr\n"
    "ldp x29, x30, [sp], #16\nret\n");

// One call per interval. The target and its callee together execute six
// instructions, including three memory instructions. Exclude the outer BL.
extern "C" void calls();
asm(".text\n.p2align 2\n.global testCall\n"
    "outerTarget:\nstp x29, x30, [sp, #-16]!\nbl firstRange\nldp x29, x30, [sp], #16\nret\n"
    "calls:\nstp x29, x30, [sp, #-16]!\n"
    "mov x1, #0x100\nmov x2, #512\nmov x3, #3\nmov w4, #16\nbl testSwap\n"
    "testCall:\nbl outerTarget\neor x1, x1, #0x80\nbl testSwap\n"
    "subs w4, w4, #1\nb.ne testCall\nldp x29, x30, [sp], #16\nret\n");

// Exactly two 64-byte regions. Either outcome of the test reaches 1.
extern "C" void traceRange();
asm(".text\n.p2align 6\n.space 56\n.global traceRange\n"
    "traceRange:\nmov w10, w0\ntbz w25, #31, 1f\n1: b 2f\n"
    "2: mov x0, x27\nmovz x1, #17\nmovk x1, #15, lsl #16\nadr x3, 2b\n"
    "mov x9, x30\nbl 3f\n3: br x9\n");

// Two trips around the same entry. One takes each conditional jump and
// loads two words. The other takes neither, loading and storing one word.
extern "C" void flowRange(unsigned *regs, int downcount, int test);
extern "C" void flowEnd();
asm(".text\n.p2align 4\n.global flowRange\n.global flowEnd\n"
    "flowRange:\nstp x25, x27, [sp, #-16]!\nmov x27, x0\nmov w25, w1\nmov w16, w2\n"
    "b 1f\n1: tbz w25, #31, 2f\nldr w3, [x27, #24]\nb 3f\n"
    "2: ldp w4, w5, [x27, #64]\n3: cbz w16, 4f\nstr w16, [x27, #32]\n"
    "4: stp w16, w16, [x27, #40]\nldp x25, x27, [sp], #16\nret\nflowEnd:\n");

// Exercise the interpreter call classifier with two neighboring targets.
// The second also has a valid ADR call outside the patterns we credit.
extern "C" void callForms();
asm(".text\n.p2align 12\n.global testPage, testOffset\n"
    "testPage:\nret\ntestOffset:\nret\n"
    ".p2align 12\n.global callForms\ncallForms:\nstp x29, x30, [sp, #-16]!\n"
    "mov x1, #0x100\nmov x2, #512\nmov x3, #3\nbl testSwap\n"
    ".rept 16\nbl testPage\nadrp x17, testPage\nblr x17\n"
    "adrp x17, testPage\nadd x17, x17, #4\nblr x17\n"
    "adr x17, testOffset\nblr x17\neor x1, x1, #0x80\nbl testSwap\n.endr\n"
    "ldp x29, x30, [sp], #16\nret\n");

int main(int argc, char **) {
    if (argc == 9) {
        callForms();
        return 0;
    }
    if (argc == 8) {
        // Ordinary test memory. Never fault a real write-only mapping.
        alignas(16) unsigned char bytes[64]{}, scratch[64]{};
        birdMark(2, 1);
        birdMark(9, (long)scratch, sizeof(scratch));
        birdMark(7, (long)bytes, sizeof(bytes), 0);
        asm volatile("str q0, [%0]\nldr wzr, [%0]" :: "r"(scratch) : "memory");
        asm volatile("str q0, [%0]\nstr q0, [%0, #16]\nstr wzr, [%0, #8]" :: "r"(bytes) : "memory");
        birdMark(8, (long)bytes, 32, 0);
        asm volatile("ldrb wzr, [%0]" :: "r"(bytes) : "memory");
        birdMark(7, (long)bytes, sizeof(bytes), 1);
        asm volatile("str q0, [%0]\nldrb wzr, [%0]\nstur wzr, [%0, #18]" :: "r"(bytes) : "memory");
        birdMark(8, (long)bytes, 17, 1);
        birdMark(9, 0);
        birdMark(2, 0);
        return 0;
    }
    if (argc == 7) {
        unsigned regs[32]{};
        birdMark(1, (long)flowRange - 4, (long)flowRange, (long)flowEnd);
        for (int i = 1; i <= 16; ++i) {
            birdMark(2, i);
            flowRange(regs, 0, 0);
            flowRange(regs, -1, 1);
            birdMark(2, 0);
            flowRange(regs, 0, 1);
        }
        return 0;
    }
    if (argc == 6) {
        // Include a call through a register. The old PLT trace misses it.
        static unsigned char a[32768], b[32768];
        auto volatile copy = &std::memcpy;
        BirdTraffic::publish();
        for (int i = 1; i <= 16; ++i) {
            birdMark(2, i);
            std::memcpy(a, b, 256 + i);
            copy(b, a, 16383 + i);
            std::memmove(a + 1, a, 64 + i);
            std::memset(b, 7, 128 + i);
            birdMark(2, 0);
            copy(a, b, 32768);
        }
        return 0;
    }
    if (argc == 5) {
        calls();
        return 0;
    }
    if (argc == 4) {
        long start = (long)traceRange;
        birdMark(1, start - 24, start, start + 40);
        birdMark(3, start - 16, start - 8);
        for (int i = 1; i <= 16; ++i) {
            birdMark(2, i);
            traceRange();
            birdMark(2, 0);
            traceRange();
        }
        return 0;
    }
    if (argc == 3) {
        swaps();
        return 0;
    }
    if (argc == 2) {
        for (int i = 1; i <= 16; ++i) {
            birdMark(2, i);
            std::memcpy(dest, source, 64 + i);
            std::memmove(dest + 1, dest, 32 + i);
            birdMark(2, 0);
            std::memcpy(dest, source, 100);
        }
        return 0;
    }
    publish((long)firstRange);
    publish((long)secondRange);
    birdMark(2, 1);
    {
        BirdScope<BirdDraw> draw;
        birdEvent<BirdEmpty>();
        asm volatile("nop\nnop");
        {
            BirdScope<BirdState> state;
            asm volatile("nop\nnop\nnop");
        }
        asm volatile("nop\nnop");
    }
    visit((long)firstRange);
    visit((long)secondRange);
    birdMark(2, 0);
    return 0;
}
