/* SPDX-License-Identifier: GPL-2.0-or-later
 * Differential numeric test of the actual pinned SCSP DSP implementation.
 * No core audio is played, exported or captured; no external ROM/content.
 */
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "scspdsp.h"

enum { RAM_WORDS = 0x40000, PROGRAM_STEPS = 128 };
ScspDsp scsp_dsp_ref, scsp_dsp_trial;
void ScspDspExec_ref(ScspDsp *, int, u8 *);
void ScspDspExec_trial(ScspDsp *, int, u8 *);
u16 bird_dsp_int_to_float_ref(u32);
u16 bird_dsp_int_to_float_trial(u32);
static uint16_t ref_ram[RAM_WORDS], trial_ram[RAM_WORDS];

static uint64_t rng;
static uint32_t rnd(void)
{
    rng ^= rng >> 12;
    rng ^= rng << 25;
    rng ^= rng >> 27;
    return (uint32_t)((rng * UINT64_C(2685821657736338717)) >> 32);
}
static uint64_t rnd64(void)
{
    /* Sequenced explicitly: C does not specify argument/evaluation order. */
    uint64_t hi = rnd();
    return (hi << 32) | rnd();
}
static s32 signed_bits(unsigned bits)
{
    return (s32)((rnd() & ((1u << bits) - 1)) ^ (1u << (bits - 1))) -
        (s32)(1u << (bits - 1));
}

static void initialize(ScspDsp *d, uint16_t *ram)
{
    /* Zero padding before populating every declared field. */
    memset(d, 0, sizeof *d);
    for (unsigned i = 0; i < 64; ++i) d->coef[i] = rnd() & 0x1fff;
    for (unsigned i = 0; i < 32; ++i) d->madrs[i] = (u16)rnd();
    for (unsigned i = 0; i < PROGRAM_STEPS; ++i) d->mpro[i] = rnd64();
    for (unsigned i = 0; i < 128; ++i) d->temp[i] = rnd() & 0xffffff;
    for (unsigned i = 0; i < 32; ++i) d->mems[i] = signed_bits(24);
    for (unsigned i = 0; i < 16; ++i) d->mixs[i] = signed_bits(20);
    for (unsigned i = 0; i < 16; ++i) d->efreg[i] = (s16)signed_bits(16);
    for (unsigned i = 0; i < 2; ++i) d->exts[i] = (s16)signed_bits(16);
    d->rbl = rnd() & 3;
    d->rbp = rnd() & 0x3f;
    d->mdec_ct = rnd() & ((0x2000u << d->rbl) - 1);
    d->inputs = signed_bits(24);
    d->b = signed_bits(26);
    d->x = signed_bits(24);
    d->y = (s16)signed_bits(13);
    d->acc = signed_bits(26);
    d->shifted = signed_bits(24);
    d->y_reg = rnd() & 0xffffff;
    d->frc_reg = rnd() & 0x1fff;
    d->adrs_reg = rnd() & 0xfff;
    d->mul_out = signed_bits(26);
    d->mrd_value = rnd() & 0xffffff;
    d->need_read = rnd() % 3;
    d->need_nofl = rnd() & 1;
    d->io_addr = rnd() & 0x3ffff;
    d->need_write = rnd() & 1;
    d->write_data = (u16)rnd();
    d->updated = rnd() & 1;
    d->last_step = rnd() % 129;
    d->product = signed_bits(26);
    d->read_value = (u32)signed_bits(24);
    d->write_value = rnd() & 0xffff;
    d->read_pending = rnd() % 3;
    d->write_pending = rnd() & 1;
    d->shift_reg = rnd() & 0x3ffffff;
    for (unsigned i = 0; i < RAM_WORDS; ++i) ram[i] = (u16)rnd();
}

/* Mirror the ordinary byte/word register-write semantics in locked scsp.c,
 * at 0x700..0x77f (COEF) and 0x800..0xbff (MPRO). These are fixture inputs,
 * not replacement production writes. Always apply the same edit to both.
 */
static void coef_write(ScspDsp *d, unsigned index, unsigned width,
                       unsigned lane, u16 value)
{
    if (width == 16) {
        d->coef[index] = value >> 3;
    } else {
        const u16 raw = (u16)(d->coef[index] << 3);
        const u16 v = value & 0xff;
        d->coef[index] = lane ? ((raw & 0xff00) | v) >> 3
                             : ((raw & 0x00ff) | (v << 8)) >> 3;
    }
}
static void program_write(ScspDsp *d, unsigned index, unsigned width,
                          unsigned lane, u16 value)
{
    const unsigned shift = 64 - width * (lane + 1);
    const uint64_t mask = width == 16 ? UINT64_C(0xffff) : UINT64_C(0xff);
    d->mpro[index] = (d->mpro[index] & ~(mask << shift)) |
                    (((uint64_t)value & mask) << shift);
    if (width == 16) d->updated = 1;
    /* Upstream word writes set updated, byte writes do not. */
}

#define FIELDS(X) \
 X(nxadr,2) X(adreb,2) X(masa,32) X(unknown3,4) X(coef,64) X(nofl,2) \
 X(bsel,2) X(zero,2) X(negb,2) X(yrl,2) X(shift0,2) X(shift1,2) \
 X(frcl,2) X(adrl,2) X(ewa,16) X(ewt,2) X(mrd,2) X(mwt,2) X(table,2) \
 X(iwa,32) X(iwt,2) X(ira,64) X(unknown2,2) X(ysel,4) X(xsel,2) \
 X(twa,128) X(twt,2) X(tra,128) X(unknown,2)

#define DECLARE(field,n) static uint64_t hits_##field[n];
FIELDS(DECLARE)
#undef DECLARE

static uint64_t pending_hits[3][2];
static uint64_t ir_reserved, program_byte, program_word, coef_byte, coef_word, skipped_write;
static uint64_t shift_ysel_hits[4][4];
static void cover(const ScspDsp *d, unsigned pc)
{
    union ScspDspInstruction op;
    op.all = d->mpro[pc];
#define HIT(field,n) ++hits_##field[op.part.field];
    FIELDS(HIT)
#undef HIT
    ++pending_hits[d->read_pending][d->write_pending != 0];
    ++shift_ysel_hits[op.part.shift0 | (op.part.shift1 << 1)][op.part.ysel];
    if (op.part.ira >= 0x32) ++ir_reserved;
    if (!d->read_pending && d->write_pending && (d->io_addr & 0x40000))
        ++skipped_write;
}

static int check_coverage(void)
{
#define REQUIRE(field,n) for (unsigned i=0;i<(n);++i) if (!hits_##field[i]) { \
        fprintf(stderr,"field " #field " missing value %u\n",i); return 0; }
    FIELDS(REQUIRE)
#undef REQUIRE
    for (unsigned r = 0; r < 3; ++r)
        for (unsigned w = 0; w < 2; ++w)
            if (!pending_hits[r][w]) return 0;
    for (unsigned s = 0; s < 4; ++s)
        for (unsigned y = 0; y < 4; ++y)
            if (!shift_ysel_hits[s][y]) return 0;
    return ir_reserved && program_byte && program_word && coef_byte &&
           coef_word && skipped_write;
}

static int same_state(const ScspDsp *a, const ScspDsp *b, uint64_t step)
{
    if (!memcmp(a, b, sizeof *a)) return 1;
    const unsigned char *ar = (const unsigned char *)a;
    const unsigned char *br = (const unsigned char *)b;
    for (size_t i = 0; i < sizeof *a; ++i)
        if (ar[i] != br[i]) {
            fprintf(stderr,"state byte %zu differs at step %" PRIu64 ": %02x != %02x\n",
                    i, step, ar[i], br[i]);
            return 0;
        }
    return 0;
}

static int compare_ram(uint64_t step)
{
    if (!memcmp(ref_ram, trial_ram, sizeof ref_ram)) return 1;
    for (unsigned i = 0; i < RAM_WORDS; ++i)
        if (ref_ram[i] != trial_ram[i]) {
            fprintf(stderr,"RAM word 0x%x differs at step %" PRIu64 ": %04x != %04x\n",
                    i, step, ref_ram[i], trial_ram[i]);
            return 0;
        }
    return 0;
}

static int conversion(void)
{
    for (uint32_t i=0; i<0x1000000u; ++i) {
        const u16 a = bird_dsp_int_to_float_ref(i);
        const u16 b = bird_dsp_int_to_float_trial(i);
        if (a != b) {
            fprintf(stderr,"24-bit conversion %06x: %04x != %04x\n",i,a,b);
            return 0;
        }
    }
    /* The normal caller masks to 24 bits. Also retain the behavior for
     * arbitrary wider values of this static helper, for future callers. */
    for (unsigned i=0;i<1000000u;++i) {
        const u32 value = rnd();
        if (bird_dsp_int_to_float_ref(value) != bird_dsp_int_to_float_trial(value)) {
            fprintf(stderr,"wide conversion %08x differs\n",value);
            return 0;
        }
    }
    puts("converter: all 16777216 24-bit values and 1000000 wider values exact");
    return 1;
}

static int differential(uint64_t count, uint64_t scan_every)
{
    ScspDsp *a = &scsp_dsp_ref, *b = &scsp_dsp_trial;
    for (uint64_t step=0; step<count; ++step) {
        /* Restart with a fully randomized program, state and sound RAM
         * every 2048 steps. Never carry a failed epoch forward. */
        if ((step & 2047u) == 0) {
            initialize(a, ref_ram);
            memcpy(b, a, sizeof *a);
            memcpy(trial_ram, ref_ram, sizeof ref_ram);
            if ((step & 4095u) == 0) {
                /* Exercise ignored out-of-range pending write.
                 * Do not issue an invalid out-of-range pending read. */
                a->read_pending = b->read_pending = 0;
                a->write_pending = b->write_pending = 1;
                a->io_addr = b->io_addr = 0x40000 | (rnd() & 0x3ffff);
            }
        }
        const unsigned pc = step & (PROGRAM_STEPS - 1);
        if (pc == 0 && (step & 2047u)) {
            /* Advance the ring as generate_sample does after one program,
             * then change ordinary external inputs for the next sample. */
            if (!a->mdec_ct) a->mdec_ct = b->mdec_ct = 0x2000u << a->rbl;
            --a->mdec_ct; --b->mdec_ct;
            for (unsigned i=0;i<16;++i)
                a->mixs[i] = b->mixs[i] = signed_bits(20);
            for (unsigned i=0;i<2;++i)
                a->exts[i] = b->exts[i] = (s16)signed_bits(16);
        }

        /* Update a byte/word of the current instruction before its next
         * execution, and a neighboring instruction to catch stale caches. */
        unsigned width = (rnd() & 1) ? 16 : 8;
        unsigned lane = rnd() % (64 / width);
        u16 value = (u16)rnd();
        unsigned index = (step & 3u) ? pc : (pc + 1) & 127;
        program_write(a,index,width,lane,value);
        program_write(b,index,width,lane,value);
        if (width == 8) ++program_byte; else ++program_word;

        union ScspDspInstruction inst;
        inst.all = a->mpro[pc];
        width = (rnd() & 1) ? 16 : 8;
        lane = rnd() & 1;
        value = (u16)rnd();
        index = inst.part.coef;
        coef_write(a,index,width,lane,value);
        coef_write(b,index,width,lane,value);
        if (width == 8) ++coef_byte; else ++coef_word;

        cover(a,pc);
        const unsigned possible_write = a->io_addr;
        const int writes = !a->read_pending && a->write_pending &&
                           !(possible_write & 0x40000);
        ScspDspExec_ref(a,pc,(u8 *)ref_ram);
        ScspDspExec_trial(b,pc,(u8 *)trial_ram);
        if (!same_state(a,b,step)) return 0;
        if (writes && ref_ram[possible_write] != trial_ram[possible_write]) {
            fprintf(stderr,"actual pending write differs at step %" PRIu64 "\n",step);
            return 0;
        }
        /* Default scans the COMPLETE memory after EVERY step. Sparse scan
         * is optional for emulated target runs, and reports that weaker
         * interval. Epoch end is always scanned before reset. */
        if (!(step % scan_every) || (step & 2047u) == 2047u || step+1 == count)
            if (!compare_ram(step)) return 0;
    }
    if (!check_coverage()) {
        fputs("incomplete opcode-field/pending/mid-program coverage\n",stderr);
        return 0;
    }
    printf("dsp: %" PRIu64 " steps exact, every struct byte each step; "
           "full RAM scan interval %" PRIu64 ", all opcode-field values, "
           "all pending combinations and shift/ysel pairs\n",count,scan_every);
    printf("program byte=%" PRIu64 " word=%" PRIu64
           "; coefficient byte=%" PRIu64 " word=%" PRIu64
           "; ignored pending write=%" PRIu64 "; reserved IRA=%" PRIu64 "\n",
           program_byte,program_word,coef_byte,coef_word,skipped_write,ir_reserved);
    return 1;
}

/* Single-arm modeled screen: neither comparison nor conversion sweep runs
 * inside this experiment. Both arms see the same deterministic input stream.
 * Use the full differential above as the correctness gate. Only the
 * function-attributed modeled counts, not harness wall time, rank variants. */
static uint64_t digest(uint64_t h, const void *p, size_t n)
{
    const unsigned char *b = p;
    while (n--) h = (h ^ *b++) * UINT64_C(1099511628211);
    return h;
}
static int benchmark(int trial, uint64_t count)
{
    ScspDsp *s = trial ? &scsp_dsp_trial : &scsp_dsp_ref;
    uint16_t *ram = trial ? trial_ram : ref_ram;
    void (*exec)(ScspDsp *, int, u8 *) = trial ? ScspDspExec_trial : ScspDspExec_ref;
    uint64_t result = UINT64_C(14695981039346656037);
    for (uint64_t step = 0; step < count; ++step) {
        if ((step & 16383u) == 0)
            initialize(s,ram);
        const unsigned pc = step & 127;
        if (pc == 0 && (step & 16383u)) {
            if (!s->mdec_ct) s->mdec_ct = 0x2000u << s->rbl;
            --s->mdec_ct;
            for (unsigned i=0;i<16;++i) s->mixs[i] = signed_bits(20);
            for (unsigned i=0;i<2;++i) s->exts[i] = (s16)signed_bits(16);
        }
        unsigned width = (rnd() & 1) ? 16 : 8;
        unsigned lane = rnd() % (64 / width);
        u16 value = (u16)rnd();
        unsigned index = (step & 3u) ? pc : (pc + 1) & 127;
        program_write(s,index,width,lane,value);
        union ScspDspInstruction inst;
        inst.all = s->mpro[pc];
        width = (rnd() & 1) ? 16 : 8;
        lane = rnd() & 1;
        value = (u16)rnd();
        coef_write(s,inst.part.coef,width,lane,value);
        exec(s,pc,(u8 *)ram);
        if ((step & 16383u) == 16383u || step + 1 == count) {
            result = digest(result,s,sizeof *s);
            result = digest(result,ram,sizeof ref_ram);
        }
    }
    printf("bench: %" PRIu64 " steps digest=%016" PRIx64 "\n",count,result);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc > 1 && (!strcmp(argv[1],"ref") || !strcmp(argv[1],"trial"))) {
        const uint64_t n = argc > 2 ? strtoull(argv[2],NULL,0) : 1000000;
        rng = argc > 3 ? strtoull(argv[3],NULL,0) : UINT64_C(0x628013ff45b6a93d);
        if (!n || !rng) return 2;
        return benchmark(!strcmp(argv[1],"trial"),n);
    }
    const uint64_t count = argc > 1 ? strtoull(argv[1],NULL,0) : 1000000;
    const uint64_t scan_every = argc > 2 ? strtoull(argv[2],NULL,0) : 1;
    const uint64_t seed = argc > 3 ? strtoull(argv[3],NULL,0) : UINT64_C(0x628013ff45b6a93d);
    if (!count || !scan_every || !seed) return 2;
    rng = seed;
    printf("seed=%016" PRIx64 "; sizeof ScspDsp=%zu\n",seed,sizeof(ScspDsp));
    if (!conversion()) return 1;
    rng = seed;
    return differential(count,scan_every) ? 0 : 1;
}
