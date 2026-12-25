// SPDX-License-Identifier: GPL-2.0-or-later
// Original sound exerciser UI, protocol verifier and frame driver.
#include "ds.h"

#define IPC_CNT  0x04000184u
#define IPC_SEND 0x04000188u
#define IPC_RECV 0x04100000u

#define RGB5(r,g,b) ((u16)(0x8000u | (r) | ((g) << 5) | ((b) << 10)))
#define DARK RGB5(2,3,5)
#define FAINT RGB5(6,7,9)
#define CYAN RGB5(4,24,30)
#define GREEN RGB5(5,26,10)
#define RED RGB5(30,4,4)
#define WHITE RGB5(31,31,31)
#define AMBER RGB5(31,19,2)

static void rect(u32 x, u32 y, u32 w, u32 h, u16 color)
{
    for (u32 row = 0; row < h; ++row) {
        u32 base = 0x06800000u + (((y + row) << 8) + x) * 2u;
        u32 col = 0;
        if ((base & 2u) && w) { R16(base) = color; ++col; }
        for (; col + 1 < w; col += 2)
            R32(base + col * 2u) = (u32)color | ((u32)color << 16);
        if (col < w) R16(base + col * 2u) = color;
    }
}

static void channels(u32 seen, u32 active)
{
    static u32 prev_seen, prev_active, ready;
    for (u32 c = 0; c < 16; ++c) {
        if (ready && !(((seen ^ prev_seen) | (active ^ prev_active)) & (1u << c))) continue;
        u32 x = 12u + (c & 7u) * 30u;
        u32 y = 22u + (c >> 3) * 25u;
        rect(x, y, 22, 18, (seen & (1u << c)) ? GREEN : FAINT);
        rect(x + 4, y + 4, 14, 10,
            (active & (1u << c)) ? WHITE :
            (seen & (1u << c)) ? CYAN : DARK);
    }
    prev_seen=seen; prev_active=active; ready=1;
}

static void reply_cell(u32 seq, u16 color)
{
    u32 n = seq - 1;
    rect(12 + (n % 10) * 24, 81 + (n / 10) * 12, 18, 8, color);
}

static u32 command_mask(u32 seq)
{
    if (seq <= 16)
        return 1u << (seq - 1);    // all individual channels, ascending
    if (seq <= 32)
        return 1u << (32 - seq);   // reverse; swapped stereo test
    if (seq == 33)
        return 0x5555u;
    if (seq == 34)
        return 0xaaaau;
    if (seq == 35)
        return 0x00ffu;            // PCM / ADPCM
    if (seq == 36)
        return 0xff00u;            // PSG / noise
    if (seq <= 40)
        return 0xfu << ((seq - 37) * 4);
    if (seq <= 58)
        return 0xffffu;            // simultaneous sustained load
    return 0;                      // two explicit quiet requests
}

void arm9_main(void)
{
    // Engine A direct VRAM display, no fonts/assets/renderer required.
    R16(0x04000304u) |= 0x8003u;
    R8(0x04000240u) = 0x80u;       // VRAM A mapped as LCDC
    R32(0x04000000u) = 0x80u;
    R16(0x0400006cu) = 0;
    // DMA fill while forced blank; all subsequent updates occur at VBlank.
    R32(0x040000ecu) = (u32)DARK | ((u32)DARK << 16);
    R32(0x040000d4u) = 0x040000ecu;
    R32(0x040000d8u) = 0x06800000u;
    R32(0x040000dcu) = 0x85006000u;
    while (R32(0x040000dcu) & 0x80000000u) {}

    rect(12, 8, 234, 6, CYAN);
    rect(12, 72, 234, 3, CYAN);
    for (u32 n = 1; n <= 60; ++n)
        reply_cell(n, FAINT);
    rect(12, 157, 232, 8, FAINT);
    rect(12, 170, 232, 14, AMBER);
    channels(0, 0);
    ds_vblank();
    R32(0x04000000u) = 0x00020000u;

    // Never flush the peer's pending data. No ARM9 IRQ setup needed.
    R16(IPC_CNT) = 0xc000u;
    u32 sent = 0;
    u32 got = 0;
    u32 timer_got = 0;
    u32 last_tick = 0;
    u32 seen = 0;
    u32 active = 0;
    u32 fail = 0;
    for (u32 frame = 0; frame < 1800; ++frame) {
        ds_vblank();
        while (!(R16(IPC_CNT) & 0x0100u)) {
            u32 msg = R32(IPC_RECV);
            u32 kind = msg >> 24;
            u32 seq = (msg >> 16) & 0xffu;
            u32 data = msg & 0xffffu;
            if (kind == 0xc7u && seq == got + 1 &&
                seq <= sent && timer_got == got) {
                ++got;
                active = data;
                seen |= active;
                if (active != command_mask(seq)) {
                    fail = 1;
                    reply_cell(seq, RED);
                } else
                    reply_cell(seq, AMBER);  // IRQ ACK, timer proof pending
                channels(seen, active);
            } else if (kind == 0xd7u && seq == got &&
                seq == timer_got + 1) {
                ++timer_got;
                if ((seq > 1 && data <= last_tick) ||
                    active != command_mask(seq)) {
                    fail = 1;
                    reply_cell(seq, RED);
                } else
                    reply_cell(seq, GREEN);
                last_tick = data;
            } else {
                fail = 1;
            }
        }
        if (R16(IPC_CNT) & 0x4000u) {
            fail = 1;
            R16(IPC_CNT) = 0xc000u;   // acknowledge error, keep enabled
        }
        if (frame % 30u == 0) {
            if (sent != got || sent != timer_got)
                fail = 1;
            ++sent;
            if (!(R16(IPC_CNT) & 2u))
                R32(IPC_SEND) = 0xa7000000u | (sent << 16) |
                    command_mask(sent);
            else
                fail = 1;
            rect(12, 157, (sent * 232u) / 60u, 8, CYAN);
        }
    }
    // Exact final success state (no time-dependent pixel or timer value).
    // Green footer + all 60 green cells + 16 seen channels = pass.
    if (sent != 60 || got != 60 || timer_got != 60 ||
        active != 0 || seen != 0xffffu || !last_tick)
        fail = 1;
    rect(12, 170, 232, 14, fail ? RED : GREEN);

    // Hold the final frame. ARM7 has already received quiet requests
    // and has its own independent timer watchdog if IPC failed.
    for (;;)
        ds_vblank();
}
