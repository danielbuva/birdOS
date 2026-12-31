/* SPDX-License-Identifier: MIT */
/* Stick position to -1..1, nothing near the middle, fine movement just past it. */
static float tilt(int value) {
    float v = value / 32767.0f, dead = 0.18f;
    float past = (v < 0 ? -v : v) - dead;
    if (past <= 0) return 0;
    past /= 1 - dead;
    return (v < 0 ? -past : past) * past;
}
