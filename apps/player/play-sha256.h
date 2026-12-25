/* SPDX-License-Identifier: GPL-2.0-or-later
 * SHA-256 as RetroArch's sha256_hash() writes it, for host tests of the small player.
 * The handheld uses its own instructions for it (bird-pair.h). */
static void sha256_hash(char *out, const uint8_t *data, size_t size)
{
    uint32_t h[8], k[64], n = 0;
    /* The fractions of the roots of the first primes. */
    for (uint32_t p = 2; n < 64; p++) {
        uint32_t d = 2;
        while (d * d <= p && p % d)
            d++;
        if (d * d <= p)
            continue;
        long double c = __builtin_cbrtl(p), s = __builtin_sqrtl(p);
        k[n] = (uint32_t)((c - (uint32_t)c) * 4294967296.0L);
        if (n < 8)
            h[n] = (uint32_t)((s - (uint32_t)s) * 4294967296.0L);
        n++;
    }
    size_t whole = (size + 9 + 63) / 64;
    for (size_t b = 0; b < whole; b++) {
        uint32_t w[64], v[8];
        for (int i = 0; i < 16; i++) {
            w[i] = 0;
            for (int j = 0; j < 4; j++) {
                size_t at = b * 64 + i * 4 + j;
                uint8_t c = at < size ? data[at] : at == size ? 0x80 :
                            at >= whole * 64 - 8 ? (uint8_t)((uint64_t)size * 8 >> 8 * (whole * 64 - 1 - at)) : 0;
                w[i] = w[i] << 8 | c;
            }
        }
#define R(x, r) ((x) >> (r) | (x) << (32 - (r)))
        for (int i = 16; i < 64; i++)
            w[i] = w[i - 16] + (R(w[i - 15], 7) ^ R(w[i - 15], 18) ^ w[i - 15] >> 3) + w[i - 7] +
                   (R(w[i - 2], 17) ^ R(w[i - 2], 19) ^ w[i - 2] >> 10);
        memcpy(v, h, sizeof(v));
        for (int i = 0; i < 64; i++) {
            uint32_t t = v[7] + (R(v[4], 6) ^ R(v[4], 11) ^ R(v[4], 25)) + ((v[4] & v[5]) ^ (~v[4] & v[6])) + k[i] + w[i];
            uint32_t u = (R(v[0], 2) ^ R(v[0], 13) ^ R(v[0], 22)) + ((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
            memmove(v + 1, v, 28);
            v[4] += t;
            v[0] = t + u;
        }
#undef R
        for (int i = 0; i < 8; i++)
            h[i] += v[i];
    }
    for (int i = 0; i < 8; i++)
        sprintf(out + i * 8, "%08x", (unsigned)h[i]);
}
