/* The code on the screen, turned into proof (docs/TRANSFER.md#who-may-write).
 *
 * The code never crosses the network. Both sides stretch it into a key, and
 * each request carries an HMAC made with that key and a number used once. So
 * a recording of an open network holds nothing that can be sent again.
 * SHA-256 as in FIPS 180-4, HMAC as in RFC 2104. page-seal.js is the other side. */
#ifndef BIRD_SEAL_H
#define BIRD_SEAL_H
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/types.h>
#include <unistd.h>

#define SEAL_ROUNDS 20000 /* 40 bits of code times this many hashes a guess */
#define SEAL_CODE 8
#define SEAL_MAC 32 /* hex digits sent, 128 bits */
#define SEAL_CLIENTS 256 /* pages opened with one code. One more needs a new code. */

struct sha256 {
    uint32_t h[8];
    uint64_t length;
    uint8_t block[64];
};

static void sha256_block(uint32_t h[8], const uint8_t *p)
{
    static const uint32_t k[64] = {
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
        0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
        0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
        0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
        0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
        0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
        0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};
    uint32_t w[64], v[8];
#define ROR(x, n) ((x) >> (n) | (x) << (32 - (n)))
    for (int i = 0; i < 16; i++)
        w[i] = (uint32_t)p[4 * i] << 24 | (uint32_t)p[4 * i + 1] << 16 | (uint32_t)p[4 * i + 2] << 8 | p[4 * i + 3];
    for (int i = 16; i < 64; i++)
        w[i] = w[i - 16] + w[i - 7] + (ROR(w[i - 15], 7) ^ ROR(w[i - 15], 18) ^ w[i - 15] >> 3) +
               (ROR(w[i - 2], 17) ^ ROR(w[i - 2], 19) ^ w[i - 2] >> 10);
    memcpy(v, h, sizeof(v));
    for (int i = 0; i < 64; i++) {
        uint32_t a = v[7] + (ROR(v[4], 6) ^ ROR(v[4], 11) ^ ROR(v[4], 25)) +
                     ((v[4] & v[5]) ^ (~v[4] & v[6])) + k[i] + w[i];
        uint32_t b = (ROR(v[0], 2) ^ ROR(v[0], 13) ^ ROR(v[0], 22)) +
                     ((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
        memmove(v + 1, v, 7 * sizeof(*v));
        v[4] += a;
        v[0] = a + b;
    }
#undef ROR
    for (int i = 0; i < 8; i++)
        h[i] += v[i];
}

static void sha256_start(struct sha256 *s)
{
    static const uint32_t h[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                                  0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    memcpy(s->h, h, sizeof(h));
    s->length = 0;
}

static void sha256_add(struct sha256 *s, const void *data, size_t n)
{
    const uint8_t *p = data;
    while (n) {
        size_t at = s->length % 64, take = 64 - at < n ? 64 - at : n;
        memcpy(s->block + at, p, take);
        s->length += take;
        p += take;
        n -= take;
        if (at + take == 64)
            sha256_block(s->h, s->block);
    }
}

static void sha256_end(struct sha256 *s, uint8_t out[32])
{
    uint64_t bits = s->length * 8;
    uint8_t pad[72] = {0x80}, size[8];
    for (int i = 0; i < 8; i++)
        size[i] = (uint8_t)(bits >> (56 - 8 * i));
    sha256_add(s, pad, (119 - s->length % 64) % 64 + 1);
    sha256_add(s, size, 8);
    for (int i = 0; i < 32; i++)
        out[i] = (uint8_t)(s->h[i / 4] >> (24 - 8 * (i % 4)));
}

static void seal_hmac(const uint8_t key[32], const void *data, size_t n, uint8_t out[32])
{
    struct sha256 s;
    uint8_t pad[64];
    for (int round = 0; round < 2; round++) {
        for (int i = 0; i < 64; i++)
            pad[i] = (uint8_t)((i < 32 ? key[i] : 0) ^ (round ? 0x5c : 0x36));
        sha256_start(&s);
        sha256_add(&s, pad, 64);
        sha256_add(&s, round ? out : data, round ? 32 : n);
        sha256_end(&s, out);
    }
}

static void seal_hex(const uint8_t *in, size_t n, char *out)
{
    for (size_t i = 0; i < n; i++)
        sprintf(out + 2 * i, "%02x", in[i]);
}

/* Constant time, so a guess learns nothing from how long the answer took. */
static bool seal_same(const char *a, const char *b, size_t n)
{
    unsigned char wrong = 0;
    for (size_t i = 0; i < n; i++)
        wrong |= (unsigned char)(a[i] ^ b[i]);
    return !wrong;
}

static bool seal_random(void *out, size_t n)
{
    int fd = open("/dev/urandom", O_RDONLY | O_CLOEXEC);
    ssize_t got = fd < 0 ? -1 : read(fd, out, n);
    if (fd >= 0)
        close(fd);
    return got == (ssize_t)n;
}

/* No 0/O, 1/I/L or U, so nobody mistypes it. */
static const char seal_letters[] = "23456789ABCDEFGHJKMNPQRSTVWXYZ#$";

static bool seal_new_code(char code[SEAL_CODE + 1])
{
    int at = 0;
    while (at < SEAL_CODE) {
        uint8_t r;
        if (!seal_random(&r, 1))
            return false;
        if ((r &= 31) < 30)
            code[at++] = seal_letters[r];
    }
    code[SEAL_CODE] = 0;
    return true;
}

static void seal_key(const char *code, const char *salt, uint8_t key[32])
{
    struct sha256 s;
    uint8_t first[32];
    sha256_start(&s);
    sha256_add(&s, "bird-phone 1\n", 13);
    sha256_add(&s, salt, strlen(salt));
    sha256_add(&s, "\n", 1);
    sha256_add(&s, code, strlen(code));
    sha256_end(&s, first);
    memcpy(key, first, 32);
    for (int i = 0; i < SEAL_ROUNDS; i++) {
        sha256_start(&s);
        sha256_add(&s, key, 32);
        sha256_add(&s, first, 32);
        sha256_end(&s, key);
    }
}

/* Who has shown the code, and which numbers they have used. */
struct seal_client {
    char name[17];
    uint64_t newest, seen; /* seen: a bit for each of the 64 numbers up to newest */
};

struct seal {
    uint8_t key[32];
    char salt[33];
    struct seal_client clients[SEAL_CLIENTS]; /* none is ever forgotten: its recordings would count again */
    int wrong;
};

static bool seal_start(struct seal *seal, const char *code)
{
    uint8_t salt[16];
    memset(seal, 0, sizeof(*seal));
    if (!seal_random(salt, sizeof(salt)))
        return false;
    seal_hex(salt, sizeof(salt), seal->salt);
    seal_key(code, seal->salt, seal->key);
    return true;
}

static bool seal_name_ok(const char *name)
{
    return strlen(name) == 16 && strspn(name, "0123456789abcdef") == 16;
}

/* The proof is "NAME.NUMBER.MAC" over what. Number 0 introduces a client. */
static bool seal_check(struct seal *seal, const char *proof, const char *what)
{
    char name[17], mac[SEAL_MAC + 1], want[65], text[4096];
    unsigned long long number;
    uint8_t raw[32];
    struct seal_client *client = NULL, *unused = NULL;
    int end = 0, n;
    if (sscanf(proof, "%16[0-9a-f].%19llu.%32[0-9a-f]%n", name, &number, mac, &end) != 3 ||
        proof[end] || !seal_name_ok(name) || strlen(mac) != SEAL_MAC)
        return false;
    n = snprintf(text, sizeof(text), "%s\n%llu\n%s", name, number, what);
    if (n < 0 || n >= (int)sizeof(text))
        return false;
    seal_hmac(seal->key, text, (size_t)n, raw);
    seal_hex(raw, 32, want);
    if (!seal_same(mac, want, SEAL_MAC)) {
        seal->wrong++;
        return false;
    }
    for (int i = 0; i < SEAL_CLIENTS && !client && !unused; i++) {
        if (!strcmp(seal->clients[i].name, name))
            client = &seal->clients[i];
        else if (!seal->clients[i].name[0])
            unused = &seal->clients[i];
    }
    if (!client) {
        /* A replayed introduction gets no further than this line. */
        if (number || !unused)
            return false;
        client = unused;
        strcpy(client->name, name);
    }
    if (!number)
        return true;
    if (number > client->newest) {
        uint64_t by = number - client->newest;
        client->seen = by < 64 ? client->seen << by : 0;
        client->newest = number;
    }
    if (client->newest - number >= 64 || client->seen >> (client->newest - number) & 1)
        return false;
    client->seen |= 1ULL << (client->newest - number);
    return true;
}

/* Encrypts or decrypts one secret. The page picks a new random nonce for each,
 * so no two texts ever share a key stream. */
__attribute__((unused)) static void seal_stream(const struct seal *seal, const char *nonce, uint8_t *data, size_t n)
{
    char text[64];
    uint8_t block[32];
    for (size_t i = 0; i < n; i++) {
        if (i % 32 == 0) {
            int size = snprintf(text, sizeof(text), "secret\n%.16s\n%zu", nonce, i / 32);
            seal_hmac(seal->key, text, (size_t)size, block);
        }
        data[i] ^= block[i % 32];
    }
}
#endif
