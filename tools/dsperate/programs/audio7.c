// SPDX-License-Identifier: GPL-2.0-or-later
// Original dual-CPU sound/interrupt diagnostic. No imported samples.
#include "ds.h"

#define IPC_CNT  0x04000184u
#define IPC_SEND 0x04000188u
#define IPC_RECV 0x04100000u
#define IME      0x04000208u
#define IE       0x04000210u
#define IF       0x04000214u
#define TM0_LO   0x04000100u
#define TM0_HI   0x04000102u
#define IRQ_FIFO (1u << 18)
#define IRQ_T0   (1u << 3)
#define MASTER   0x04000500u

// All data is locally authored periodic diagnostic signal or synthetic
// ADPCM nibble pattern; not a composition, song or recording.
static const s8 pulse8[32] __attribute__((aligned(4))) = {
     0, 16, 32, 48, 64, 48, 32, 16,
     0,-16,-32,-48,-64,-48,-32,-16,
     0, 16, 32, 48, 64, 48, 32, 16,
     0,-16,-32,-48,-64,-48,-32,-16
};
static const s16 pulse16[16] __attribute__((aligned(4))) = {
     0, 6000, 12000, 16000, 12000, 6000, 0, -6000,
    -12000,-16000,-12000,-6000,0,3000,0,-3000
};
// Header (zero predictor, small step index), then 28 bytes of deltas.
static const u32 test_adpcm[8] __attribute__((aligned(4))) = {
    0x00140000u, 0x99891110u, 0x89981101u, 0x99891110u,
    0x89981101u, 0x99891110u, 0x89981101u, 0x99891110u
};

static volatile u32 timer_ticks, deadline, next_seq, expired;

static void stop_channels(void)
{
    for (u32 c = 0; c < 16; ++c)
        R32(0x04000400u + (c << 4)) = 0;
}

static u32 set_channels(u32 seq, u32 mask)
{
    stop_channels();
    R16(MASTER) = mask ? 0x807fu : 0;
    // Conservative volume, alternating stereo placement. All-channel
    // phases intentionally overlap, rather than playing a tune.
    u32 vol = (mask && !(mask & (mask - 1))) ? 24u : 6u;
    for (u32 c = 0; c < 16; ++c) {
        if (!(mask & (1u << c)))
            continue;
        u32 r = 0x04000400u + (c << 4);
        u32 pan = ((c ^ seq) & 1u) ? 100u : 27u;
        u32 timer = 0xf500u + (c & 3u) * 0x70u;
        u32 format;
        u32 loop = 0;
        u32 len = 8;                 // 32 bytes, counts are in words
        u32 src = (u32)pulse8;
        if (c < 7) {
            format = c & 1u;        // PCM8 or PCM16
            if (format)
                src = (u32)pulse16;
        } else if (c == 7) {
            format = 2;             // IMA-ADPCM, header before loop
            src = (u32)test_adpcm;
            loop = 1;
            len = 7;
        } else {
            format = 3;             // duty generators 8..13; noise 14..15
            src = 0;
            len = 0;
        }
        R32(r + 4) = src;
        R32(r + 8) = timer | (loop << 16);
        R32(r + 12) = len;
        R32(r) = 0x80000000u | (format << 29) |
            ((format < 3 ? 1u : 0u) << 27) |
            ((c & 7u) << 24) | (pan << 16) | vol;
    }
    u32 active = 0;
    for (u32 c = 0; c < 16; ++c)
        if (R32(0x04000400u + (c << 4)) & 0x80000000u)
            active |= 1u << c;
    return active;
}

// Ordinary ABI callback invoked by the ARM7 BIOS IRQ trampoline.
// Acknowledge IF at entry, then drain the receive FIFO. Thus ACKs can
// only originate in an actual interrupt, not a polling fallback.
static void audio_irq(void)
{
    u32 pending = R32(IF) & R32(IE);
    R32(IF) = pending;
    R32(0x0380fff8u) |= pending;       // BIOS wait flags
    if (pending & IRQ_T0) {
        ++timer_ticks;
        if (deadline && timer_ticks >= deadline) {
            stop_channels();
            R16(MASTER) = 0;
            expired = 1;
            R16(TM0_HI) = 0;
            R32(IE) = IRQ_FIFO;
        }
    }
    if (pending & IRQ_FIFO) {
        while (!(R16(IPC_CNT) & 0x0100u)) {
            u32 cmd = R32(IPC_RECV);
            u32 seq = (cmd >> 16) & 0xffu;
            u32 mask = cmd & 0xffffu;
            if ((cmd >> 24) != 0xa7u || expired || seq != next_seq ||
                seq > 60u || (seq >= 59u && mask))
                continue;
            if (seq == 1u)
                deadline = timer_ticks + 1984u;  // ~31 seconds, fails safe
            u32 active = set_channels(seq, mask);
            ++next_seq;
            // Two ordered messages: measured channel-enable readback
            // and count of independent Timer 0 interrupts.
            if (!(R16(IPC_CNT) & 2u))
                R32(IPC_SEND) = 0xc7000000u | (seq << 16) | active;
            if (!(R16(IPC_CNT) & 2u))
                R32(IPC_SEND) = 0xd7000000u | (seq << 16) |
                    (timer_ticks & 0xffffu);
            if (seq == 60u) {
                deadline = 0;
                R16(TM0_HI) = 0;
                R32(IE) = IRQ_FIFO;
            }
        }
    }
}

void arm7_main(void)
{
    R32(IME) = 0;
    R32(IE) = 0;
    R32(IF) = ~0u;
    timer_ticks = deadline = expired = 0;
    next_seq = 1;
    R32(0x0380fff8u) = 0;
    R32(0x0380fffcu) = (u32)audio_irq;
    // Direct-boot firmware has already powered the amplifier. Preserve
    // the hardware power register except for enabling the sound circuit.
    R16(0x04000304u) |= 1u;
    stop_channels();
    R16(MASTER) = 0;
    R16(0x04000504u) = 0x0200u;         // centered audio DAC
    R16(IPC_CNT) = 0xc400u;             // enable FIFO, receive IRQ, clear error
    R16(TM0_HI) = 0;
    R16(TM0_LO) = 0xe000u;              // /64 -> approximately 64 Hz
    R16(TM0_HI) = 0x00c1u;             // enable, IRQ, /64
    R32(IE) = IRQ_FIFO | IRQ_T0;
    R32(IME) = 1;
#if !defined(__thumb__)
    // The synthetic DS boot path begins in a privileged mode with
    // I masked. Unmask IRQ while preserving that mode and FIQ state.
    __asm__ volatile("mrs r0,cpsr\n bic r0,r0,#0x80\n msr cpsr_c,r0"
                     ::: "r0", "memory", "cc");
#endif
    // Let actual IRQs wake ARM7; keep the CPU out of a spin/poll loop.
    // DS ARM7 HALTCNT=0x80 sleeps until IE & IF.
    for (;;)
        R8(0x04000301u) = 0x80u;
}
