// SPDX-License-Identifier: GPL-2.0-or-later
// The address of the translator's code pool varies from one run to another.
// Tell the counter where it is before the first translated instruction.
#include <cstdio>
#include "sh2core.h"
#include "sh2_dynarec_devmiyax/DynarecSh2.h"

extern "C" int blocks(void)
{
   auto *code = CompileBlocks::getInstance()->dCode;
   FILE *f = fopen("blocks", "w");
   if (!f || !code) return 0;
   fprintf(f, "%p %p\n", (void *)code, (void *)(code + CODE_STORE));
   return !fclose(f);
}
