// SPDX-License-Identifier: GPL-2.0-or-later
// The profiler and the byte comparison play exactly the same input sequence.
// Hold directions across frames, alternate idle and taps and avoid opposites.
static inline uint16_t light_pad(unsigned t)
{
    static const uint16_t dpad[] = {0, 128, 160, 32, 96, 64, 80, 16};
    return dpad[(t / 23) & 7] | (t % 31 < 6 ? 256 : 0) | (t % 47 < 8 ? 1 : 0) |
           (t % 251 == 40 ? 8 : 0) | (t % 373 == 87 ? 4 : 0);
}
