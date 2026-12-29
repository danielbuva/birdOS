// SPDX-License-Identifier: GPL-2.0-or-later
// Diagnostic build of window.c only. Check the instructions at the call,
// including the computed destination, on actual interpreter entries.
static struct qemu_plugin_register *link_reg[Threads];
static uint64_t trampoline;
enum Form { Direct, Page, PageAdd, Other };
static uint64_t forms[Frames][4];

static int64_t signed_imm(uint32_t n, unsigned bits) {
    int64_t sign = INT64_C(1) << (bits - 1);
    return ((n & (2 * sign - 1)) ^ sign) - sign;
}

static enum Form call_form(uint64_t link, const uint32_t *words) {
    uint64_t callee = bias + trampoline;
    uint32_t op = words[2];
    if ((op & 0xfc000000u) == 0x94000000u) { // BL signed imm26
        return link - 4 + 4 * signed_imm(op, 26) == callee ? Direct : Other;
    }
    // The pinned ARM64 QuickCallFunction uses SCRATCH2_64 (X17).
    if (op != 0xd63f0220u) // BLR X17
        return Other;
    bool add = (words[1] & 0xffc003ffu) == 0x91000231u; // ADD X17,X17,#imm12
    op = words[add ? 0 : 1];
    if ((op & 0x9f00001fu) != 0x90000011u) // ADRP X17
        return Other;
    uint64_t page = (link - (add ? 12 : 8)) & ~UINT64_C(4095);
    uint32_t imm = ((op >> 5) & 0x7ffff) * 4 + ((op >> 29) & 3);
    uint64_t address = page + 4096 * signed_imm(imm, 21);
    if (add)
        address += (words[1] >> 10) & 4095;
    if (address != callee)
        return Other;
    return add ? PageAdd : Page;
}

static void interpret(unsigned cpu, void *unused) {
    if (cpu + 1 != owner || boundaries < 1 || boundaries > Frames)
        return;
    g_byte_array_set_size(value, 0);
    if (!link_reg[cpu] || qemu_plugin_read_register(link_reg[cpu], value) != 8)
        abort();
    uint64_t link;
    memcpy(&link, value->data, sizeof link);
    link = GUINT64_FROM_LE(link);
    enum Form kind = Other;
    uint32_t words[3];
    g_byte_array_set_size(value, 0);
    if (link >= sizeof words && qemu_plugin_read_memory_vaddr(link - sizeof words, value, sizeof words)) {
        memcpy(words, value->data, sizeof words);
        for (unsigned i = 0; i < 3; ++i)
            words[i] = GUINT32_FROM_LE(words[i]);
        kind = call_form(link, words);
    }
    ++forms[boundaries - 1][kind];
}
