/* SHA-256 and RSA signatures, for the rescue tool and the app store. No library:
 * the rescue tool runs where there is none. The includer defines u8, u32 and u64. */
#ifndef BIRD_SIGN_H
#define BIRD_SIGN_H

/* ---- SHA-256 ---- */
struct sha { u32 h[8]; u64 bytes; u8 block[64]; };
static const u32 K[64] = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2 };
#define ROR(x, n) ((x) >> (n) | (x) << (32 - (n)))
static void sha_block(u32 *h, const u8 *p) {
    u32 w[64], v[8];
    for (int i = 0; i < 16; i++, p += 4)
        w[i] = (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3];
    for (int i = 16; i < 64; i++) {
        u32 a = w[i-15], b = w[i-2];
        w[i] = w[i-16] + w[i-7] + (ROR(a, 7) ^ ROR(a, 18) ^ a >> 3) + (ROR(b, 17) ^ ROR(b, 19) ^ b >> 10);
    }
    for (int i = 0; i < 8; i++) v[i] = h[i];
    for (int i = 0; i < 64; i++) {
        u32 t = v[7] + (ROR(v[4], 6) ^ ROR(v[4], 11) ^ ROR(v[4], 25)) + ((v[4] & v[5]) ^ (~v[4] & v[6])) + K[i] + w[i];
        u32 s = (ROR(v[0], 2) ^ ROR(v[0], 13) ^ ROR(v[0], 22)) + ((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
        for (int j = 7; j; j--) v[j] = v[j-1];
        v[4] += t;
        v[0] = t + s;
    }
    for (int i = 0; i < 8; i++) h[i] += v[i];
}
static void sha_start(struct sha *s) {
    static const u32 first[8] = { 0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19 };
    for (int i = 0; i < 8; i++) s->h[i] = first[i];
    s->bytes = 0;
}
static void sha_add(struct sha *s, const u8 *p, u64 n) {
    u64 used = s->bytes & 63;
    s->bytes += n;
    while (n) {
        if (!used && n >= 64) { sha_block(s->h, p); p += 64; n -= 64; continue; }
        s->block[used++] = *p++;
        n--;
        if (used == 64) { sha_block(s->h, s->block); used = 0; }
    }
}
static void sha_end(struct sha *s, u8 *digest) {
    u64 bits = s->bytes * 8;
    u8 pad = 0x80;
    do { sha_add(s, &pad, 1); pad = 0; } while ((s->bytes & 63) != 56);
    for (int i = 7; i >= 0; i--) { u8 b = (u8)(bits >> 8*i); sha_add(s, &b, 1); }
    for (int i = 0; i < 32; i++) digest[i] = (u8)(s->h[i/4] >> (24 - 8*(i%4)));
}

/* ---- RSA PKCS#1 v1.5, exponent 65537, as `openssl dgst -sha256 -verify` ---- */
struct key { u32 bytes; u8 modulus[512]; };  /* big endian, top bit set */
#define MAX_LIMBS 128
static u32 modulus[MAX_LIMBS], modulus_inverse;
static int limbs_used;  /* of the key being tried */
#define LIMBS limbs_used
#define KEY_BYTES (limbs_used * 4)
static int at_least(const u32 *a, const u32 *b) {
    for (int i = LIMBS - 1; i >= 0; i--) if (a[i] != b[i]) return a[i] > b[i];
    return 1;
}
static void subtract(u32 *a, const u32 *b) {
    u64 borrow = 0;
    for (int i = 0; i < LIMBS; i++) {
        u64 v = (u64)a[i] - b[i] - borrow;
        a[i] = (u32)v;
        borrow = v >> 63;
    }
}
/* Montgomery product: to = a * b / 2^(32*LIMBS) mod modulus. */
static void multiply(u32 *to, const u32 *a, const u32 *b) {
    u32 t[MAX_LIMBS + 2];
    for (int i = 0; i < LIMBS + 2; i++) t[i] = 0;
    for (int i = 0; i < LIMBS; i++) {
        u64 carry = 0;
        for (int j = 0; j < LIMBS; j++) { carry += (u64)a[j] * b[i] + t[j]; t[j] = (u32)carry; carry >>= 32; }
        carry += t[LIMBS]; t[LIMBS] = (u32)carry; t[LIMBS+1] = (u32)(carry >> 32);
        u32 m = t[0] * modulus_inverse;
        carry = ((u64)m * modulus[0] + t[0]) >> 32;
        for (int j = 1; j < LIMBS; j++) { carry += (u64)m * modulus[j] + t[j]; t[j-1] = (u32)carry; carry >>= 32; }
        carry += t[LIMBS]; t[LIMBS-1] = (u32)carry; t[LIMBS] = t[LIMBS+1] + (u32)(carry >> 32);
    }
    if (t[LIMBS] || at_least(t, modulus)) subtract(t, modulus);
    for (int i = 0; i < LIMBS; i++) to[i] = t[i];
}
static void limbs(u32 *to, const u8 *bytes) {
    for (int i = 0; i < LIMBS; i++) {
        const u8 *p = bytes + KEY_BYTES - 4*(i+1);
        to[i] = (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3];
    }
}
static int signed_by(const struct key *key, const u8 *digest, const u8 *signature, u64 size) {
    static const u8 prefix[19] = { 0x30,0x31,0x30,0x0d,0x06,0x09,0x60,0x86,0x48,0x01,0x65,0x03,0x04,0x02,0x01,0x05,0x00,0x04,0x20 };
    u32 base[MAX_LIMBS], power[MAX_LIMBS], one[MAX_LIMBS];
    if (size != key->bytes) return 0;
    limbs_used = (int)(key->bytes / 4);
    limbs(modulus, key->modulus);
    modulus_inverse = 1;
    for (int i = 0; i < 5; i++) modulus_inverse *= 2 - modulus[0] * modulus_inverse;
    modulus_inverse = -modulus_inverse;
    limbs(base, signature);
    if (at_least(base, modulus)) return 0;
    /* Into Montgomery form by doubling: no division needed. */
    for (int bit = 0; bit < 32*LIMBS; bit++) {
        u32 carry = 0;
        for (int i = 0; i < LIMBS; i++) { u32 next = base[i] >> 31; base[i] = base[i] << 1 | carry; carry = next; }
        if (carry || at_least(base, modulus)) subtract(base, modulus);
    }
    for (int i = 0; i < LIMBS; i++) { power[i] = base[i]; one[i] = !i; }
    for (int i = 0; i < 16; i++) multiply(power, power, power);
    multiply(power, power, base);
    multiply(power, power, one);
    for (int i = 0; i < KEY_BYTES; i++) {
        int left = KEY_BYTES - i;  /* bytes from here to the end */
        u8 expected = left <= 32 ? digest[32-left] : left <= 51 ? prefix[51-left] :
                      left == 52 ? 0 : i == 0 ? 0 : i == 1 ? 1 : 0xff;
        if ((u8)(power[(left-1)/4] >> (8*((left-1)%4))) != expected) return 0;
    }
    return 1;
}

#endif
