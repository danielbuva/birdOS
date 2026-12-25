// SPDX-License-Identifier: GPL-2.0-or-later
#include "ds.h"
void arm7_main(void)
{
    for (;;) R8(0x04000301u) = 0x80;
}
