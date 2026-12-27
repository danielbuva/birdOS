// SPDX-License-Identifier: GPL-2.0-or-later
#include "probe.h"

int main() {
    birdMark(2, 1);
    {
        BirdScope<BirdDraw> draw;
        asm volatile("nop\nnop");
        {
            BirdScope<BirdState> state;
            asm volatile("nop\nnop\nnop");
        }
        asm volatile("nop\nnop");
    }
    birdMark(2, 0);
    return 0;
}
