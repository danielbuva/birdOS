// SPDX-License-Identifier: GPL-2.0-or-later
#include "probe.h"

// Two stand-ins for the main and Media Engine JITs. Each range has four
// entry points eight bytes apart, with one load and one return at each.
extern "C" void firstRange();
extern "C" void secondRange();
asm(".text\n.p2align 2\n"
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

int main() {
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
