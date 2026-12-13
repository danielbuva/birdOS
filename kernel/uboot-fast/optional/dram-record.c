/* Offline feasibility test only. No reader, sector assignment or SPL hook.
 * A caller must bound the entire training/alias test, reset the hardware
 * before full detection on failure and always negotiate the card live.
 * Version 1 identifies this board, DRAM algorithm and timing profile.
 * Change it whenever those inputs change. All integers are little endian.
 */
typedef unsigned int u32;
typedef unsigned char u8;

static u32 word(const u8 *p)
{
    return p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24;
}

/* Returns the validated capacity in MiB or zero to require a full probe.
 * train must verify the controller mapping and memory aliases, then return
 * the measured capacity. CRC covers reserved bytes as well as the fields.
 */
u32 bird_try_record(const u8 *sector, unsigned long length, const u32 sid[4],
                    u32 (*train)(u32 cols, u32 rows, u32 ranks, u32 full))
{
    if (!sector || length != 512 || !sid || !train ||
        word(sector) != 0x44524942 || word(sector + 4) != 0x314d4152 ||
        word(sector + 8) != 1)
        return 0;
    u32 any = 0, all = ~0u;
    for (int i = 0; i < 4; ++i) {
        if (word(sector + 12 + 4*i) != sid[i])
            return 0;
        any |= sid[i];
        all &= sid[i];
    }
    if (!any || all == ~0u)
        return 0;
    u32 cols = sector[28], rows = sector[29], ranks = sector[30], full = sector[31];
    if (cols < 8 || cols > 11 || rows < 13 || rows > 18 ||
        (ranks != 1 && ranks != 2) || full > 1)
        return 0;
    u32 mib = (1u << (cols + rows + 3 - 20)) * (full ? 4 : 2) * ranks;
    if (mib != 512 && mib != 1024 && mib != 2048)
        return 0;
    u32 crc = ~0u;
    for (int i = 0; i < 508; ++i) {
        if (i >= 32 && sector[i])
            return 0;
        crc ^= sector[i];
        for (int bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ ((0u - (crc & 1u)) & 0xedb88320u);
    }
    if (~crc != word(sector + 508))
        return 0;
    return train(cols, rows, ranks, full) == mib ? mib : 0;
}
