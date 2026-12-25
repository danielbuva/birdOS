// SPDX-License-Identifier: GPL-2.0-or-later
// One instruction at a time on an AArch64 processor, real or emulated, for selftest.py.
// Reads cases from the file named first, writes the machine state after each to the second.
// A case: the instruction, every register and the flags before it, the bytes of the two
// memory areas an instruction may touch. The areas lie at fixed addresses, so that the
// script knows them without asking.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#define CONTEXT 0x10000000ul    // what x28 points at in translated code
#define GAME 0x20000000ul       // what x29 points at
#define CONTEXT_SIZE 0x1c0
#define GAME_SIZE 256

struct frame { uint64_t x[31]; uint64_t nzcv; uint8_t v[32][16]; };
struct test { uint32_t word; uint8_t based[31]; uint8_t pad[5]; struct frame in; uint8_t context[CONTEXT_SIZE]; uint8_t game[GAME_SIZE]; };
_Static_assert(sizeof(struct frame) == 768 && sizeof(struct test) == 1512, "selftest.py packs these by hand");

void run_case(struct frame *f);
extern uint32_t selftest_slot[];

__asm__(
    ".text\n"
    ".balign 4096\n"
    ".global run_case\n"
    "run_case:\n"
    "    sub sp, sp, #192\n"
    "    stp x19, x20, [sp, #0]\n"
    "    stp x21, x22, [sp, #16]\n"
    "    stp x23, x24, [sp, #32]\n"
    "    stp x25, x26, [sp, #48]\n"
    "    stp x27, x28, [sp, #64]\n"
    "    stp x29, x30, [sp, #80]\n"
    "    stp d8, d9, [sp, #96]\n"
    "    stp d10, d11, [sp, #112]\n"
    "    stp d12, d13, [sp, #128]\n"
    "    stp d14, d15, [sp, #144]\n"
    "    str x0, [sp, #160]\n"
    "    ldr x1, [x0, #248]\n"
    "    msr nzcv, x1\n"
    "    add x1, x0, #256\n"
    "    ldp q0, q1, [x1, #0]\n    ldp q2, q3, [x1, #32]\n    ldp q4, q5, [x1, #64]\n    ldp q6, q7, [x1, #96]\n"
    "    ldp q8, q9, [x1, #128]\n    ldp q10, q11, [x1, #160]\n    ldp q12, q13, [x1, #192]\n    ldp q14, q15, [x1, #224]\n"
    "    ldp q16, q17, [x1, #256]\n    ldp q18, q19, [x1, #288]\n    ldp q20, q21, [x1, #320]\n    ldp q22, q23, [x1, #352]\n"
    "    ldp q24, q25, [x1, #384]\n    ldp q26, q27, [x1, #416]\n    ldp q28, q29, [x1, #448]\n    ldp q30, q31, [x1, #480]\n"
    "    ldp x2, x3, [x0, #16]\n    ldp x4, x5, [x0, #32]\n    ldp x6, x7, [x0, #48]\n    ldp x8, x9, [x0, #64]\n"
    "    ldp x10, x11, [x0, #80]\n    ldp x12, x13, [x0, #96]\n    ldp x14, x15, [x0, #112]\n    ldp x16, x17, [x0, #128]\n"
    "    ldp x18, x19, [x0, #144]\n    ldp x20, x21, [x0, #160]\n    ldp x22, x23, [x0, #176]\n    ldp x24, x25, [x0, #192]\n"
    "    ldp x26, x27, [x0, #208]\n    ldp x28, x29, [x0, #224]\n    ldr x30, [x0, #240]\n"
    "    ldr x1, [x0, #8]\n"
    "    ldr x0, [x0, #0]\n"
    ".global selftest_slot\n"
    "selftest_slot:\n"
    "    nop\n"
    "    str x0, [sp, #168]\n"
    "    ldr x0, [sp, #160]\n"
    "    str x1, [x0, #8]\n"
    "    stp x2, x3, [x0, #16]\n    stp x4, x5, [x0, #32]\n    stp x6, x7, [x0, #48]\n    stp x8, x9, [x0, #64]\n"
    "    stp x10, x11, [x0, #80]\n    stp x12, x13, [x0, #96]\n    stp x14, x15, [x0, #112]\n    stp x16, x17, [x0, #128]\n"
    "    stp x18, x19, [x0, #144]\n    stp x20, x21, [x0, #160]\n    stp x22, x23, [x0, #176]\n    stp x24, x25, [x0, #192]\n"
    "    stp x26, x27, [x0, #208]\n    stp x28, x29, [x0, #224]\n    str x30, [x0, #240]\n"
    "    ldr x1, [sp, #168]\n"
    "    str x1, [x0, #0]\n"
    "    mrs x1, nzcv\n"
    "    str x1, [x0, #248]\n"
    "    add x1, x0, #256\n"
    "    stp q0, q1, [x1, #0]\n    stp q2, q3, [x1, #32]\n    stp q4, q5, [x1, #64]\n    stp q6, q7, [x1, #96]\n"
    "    stp q8, q9, [x1, #128]\n    stp q10, q11, [x1, #160]\n    stp q12, q13, [x1, #192]\n    stp q14, q15, [x1, #224]\n"
    "    stp q16, q17, [x1, #256]\n    stp q18, q19, [x1, #288]\n    stp q20, q21, [x1, #320]\n    stp q22, q23, [x1, #352]\n"
    "    stp q24, q25, [x1, #384]\n    stp q26, q27, [x1, #416]\n    stp q28, q29, [x1, #448]\n    stp q30, q31, [x1, #480]\n"
    "    ldp x19, x20, [sp, #0]\n"
    "    ldp x21, x22, [sp, #16]\n"
    "    ldp x23, x24, [sp, #32]\n"
    "    ldp x25, x26, [sp, #48]\n"
    "    ldp x27, x28, [sp, #64]\n"
    "    ldp x29, x30, [sp, #80]\n"
    "    ldp d8, d9, [sp, #96]\n"
    "    ldp d10, d11, [sp, #112]\n"
    "    ldp d12, d13, [sp, #128]\n"
    "    ldp d14, d15, [sp, #144]\n"
    "    add sp, sp, #192\n"
    "    ret\n"
    ".balign 4096\n");

int main(int argc, char **argv)
{
    if (argc != 3)
        return 2;
    FILE *in = fopen(argv[1], "rb"), *out = fopen(argv[2], "wb");
    uint8_t *context = mmap((void *)CONTEXT, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
    uint8_t *game = mmap((void *)GAME, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
    if (in == NULL || out == NULL || context != (uint8_t *)CONTEXT || game != (uint8_t *)GAME)
        return 1;
    if (mprotect((void *)((uintptr_t)selftest_slot & ~4095ul), 4096, PROT_READ | PROT_WRITE | PROT_EXEC) != 0)
        return 1;
    static struct test t;
    while (fread(&t, sizeof(t), 1, in) == 1) {
        memcpy(context, t.context, CONTEXT_SIZE);
        memcpy(game, t.game, GAME_SIZE);
        for (int n = 0; n < 31; n++)
            t.in.x[n] += t.based[n] == 1 ? CONTEXT : t.based[n] == 2 ? GAME : 0;
        selftest_slot[0] = t.word;
        __builtin___clear_cache((char *)selftest_slot, (char *)(selftest_slot + 1));
        run_case(&t.in);
        if (fwrite(&t.in, sizeof(t.in), 1, out) != 1 || fwrite(context, CONTEXT_SIZE, 1, out) != 1 || fwrite(game, GAME_SIZE, 1, out) != 1)
            return 1;
    }
    return fclose(out) != 0;
}
