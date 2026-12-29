/* SPDX-License-Identifier: GPL-2.0-or-later
 * Stands in for PPSSPP's Common/Crypto/sha256.h: no name of a slot is made here. */
#include <cstddef>
#include <cstdint>
struct sha256_context { };
static void sha256_starts(sha256_context *) { }
static void sha256_update(sha256_context *, const uint8_t *, size_t) { }
static void sha256_finish(sha256_context *, uint8_t *) { }
