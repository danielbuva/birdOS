/* Compare one complete SCSP sample, including the pieces that only show
 * up at the next sample or after a new note. GPL-2.0-or-later. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "scsp.c"
#include "reference.h"

ScspDsp scsp_dsp;
static u16 old_ram[0x40000], new_ram[0x40000];
static uint32_t seed = 319;
static uint32_t draw(void)
{
   seed ^= seed << 13;
   seed ^= seed >> 17;
   seed ^= seed << 5;
   return seed;
}

static void fill(void *p, size_t n)
{
   for (size_t i = 0; i < n; i++) ((u8 *)p)[i] = draw();
}

static void slots(unsigned n)
{
   static const u16 levels[] = {0, 0x280, 0x3be, 0x3bf, 0x3ff};
   fill(new_scsp.sound_stack, sizeof new_scsp.sound_stack);
   new_scsp.debug_mode = 0;
   for (int i = 0; i < 32; ++i) {
      struct Slot *v = &new_scsp.slots[i];
      for (int j = 2; j <= 22; j += 2)
         scsp_slot_write_word(&new_scsp, 32*i+j, draw());
      scsp_slot_write_word(&new_scsp, 32*i, draw() & ~0x1000U);
      // Keep 16-bit memory accesses aligned, including slot 30's old address.
      v->regs.sa &= ~1u;
      v->state.wave = draw();
      v->state.backwards = draw() & 1;
      v->state.envelope = draw() & 3;
      v->state.output = draw(); // a quiet slot can still have an old output
      v->state.attenuation = n%4 == 0 ? 0x3ff : n%4 == 1 ? 0x280 : levels[draw()%5];
      v->state.step_count = 0;
      v->state.sample_counter = i%4 == 0 ? 0 : i%4 == 1 ? UINT32_MAX : draw();
      v->state.envelope_steps_taken = draw();
      v->state.waveform_phase_value = draw() & 0xffffff;
      v->state.sample_offset = draw() & 65535;
      v->state.address_pointer = draw() & 0x7fffe;
      v->state.lfo_counter = i%3 ? draw() : UINT32_MAX;
      v->state.lfo_pos = draw() & 255;
      if (i%5 == 0) {
         // One read just before and one just after a stack entry changes.
         v->regs.mdl = 15;
         v->regs.mdxsl = 27;
         v->regs.mdysl = 26;
      }
   }
   new_scsp.debug_mode = n%13 == 0;
   debug_instruments[0].sa = new_scsp.slots[31].regs.sa;
   debug_instruments[0].is_muted = 1;
}

static void program(unsigned n)
{
   ScspDsp *d = &scsp_dsp;
   fill(d, sizeof *d);
   for (int i = 0; i < 16; i++) d->mixs[i] = (draw() & 0xffff) - 32768;
   // Exercise quiet lanes, old effects and both signs without depending
   // on random samples happening to land on zero.
   for (int i = 0; i < 16; ++i)
      if (n%4 == 0 || (n%4 == 1 && i != 15) || (n%4 == 2 && i%2))
         d->efreg[i] = 0;
   d->io_addr &= 0x3ffff;
   d->read_pending = draw()%3;
   d->write_pending = draw()&1;
   d->updated = 0;
   d->last_step = 1 + draw()%128;
   switch (n%7) {
      case 0: d->last_step = 0; break;
      case 1: d->last_step = 128; break;
      case 2: d->updated = 1; break;
      case 3:
         // Two pending transfers must drain one at a time. The write uses
         // the address computed by the first zero instruction.
         d->read_pending = 1 + (draw()&1);
         d->write_pending = 1;
         d->last_step = 5;
         d->mpro[0] = d->mpro[1] = d->mpro[2] = d->mpro[4] = 0;
         break;
      case 4:
         // Byte writes to the program can leave last_step pointing past zeros.
         memset(d->mpro, 0, sizeof d->mpro);
         break;
      case 5:
         d->last_step = 128;
         for (int i = 0; i < 128; ++i)
            if (draw()%8) d->mpro[i] = 0;
         break;
      case 6:
         // Reserved IRA keeps the previous inputs.
         for (int i = 0; i < 128; ++i) d->mpro[i] |= (u64)0x3f << 38;
         break;
   }
}

static int equal(const char *name, const void *a, const void *b, size_t n, unsigned trial, unsigned sample)
{
   if (memcmp(a,b,n) == 0) return 1;
   const u8 *p = a, *q = b;
   size_t i = 0;
   while (p[i] == q[i]) ++i;
   fprintf(stderr,"trial %u sample %u %s byte %zu differs (%02x %02x)\n",trial,sample,name,i,p[i],q[i]);
   return 0;
}

int main(void)
{
   new_scsp_reset(&new_scsp);
   fill(old_ram,sizeof old_ram);
   memcpy(new_ram,old_ram,sizeof old_ram);
   for (unsigned n = 0; n < 512; ++n) {
      slots(n);
      program(n);
      for (unsigned k = 0; k < 8; ++k) {
         if (k == 3) {
            scsp_slot_write_byte(&new_scsp, (draw()%32)*32, 0x18);
            scsp_dsp.mpro[draw()%128] ^= (u64)1 << (draw()%64);
         }
         if (k == 5) {
            unsigned offset = (draw()%32)*32;
            scsp_slot_write_word(&new_scsp, offset, 0x1000 | (scsp_slot_read_word(&new_scsp, offset) & 255));
            scsp_dsp.updated = 1;
         }
         struct Scsp ref;
         ScspDsp before, after;
         s16 old[2], now[2], l = draw(), r = draw();
         int rbp = draw()&127, rbl = draw()&3, mvol = draw()&15;
         if (n%8 == 0) l = r = 0;
         if (n%8 == 1) { l = INT16_MIN; r = 0; }
         if (n%8 == 2) { l = 0; r = INT16_MAX; }
         if (!n && !k) {
            // No program, one lingering negative effect at the lowest send
            // level. The original rounds down and contributes -1 per side.
            mvol = 15;
            for (int i = 0; i < 32; ++i) new_scsp.slots[i].state.output = 0;
            scsp_dsp.efreg[15] = -1;
            new_scsp.slots[15].regs.efsdl = 0;
            new_scsp.slots[15].regs.efpan = 0;
         }
         memcpy(&ref,&new_scsp,sizeof ref);
         memcpy(&before,&scsp_dsp,sizeof before);
         SoundRam = (u8*)old_ram;
         reference_sample(&ref,rbp,rbl,&old[0],&old[1],mvol,l,r);
         memcpy(&after,&scsp_dsp,sizeof after);
         memcpy(&scsp_dsp,&before,sizeof before);
         SoundRam = (u8*)new_ram;
         generate_sample(&new_scsp,rbp,rbl,&now[0],&now[1],mvol,l,r);
         if (!equal("stereo",old,now,sizeof old,n,k) ||
             !equal("slots and stack",&ref,&new_scsp,sizeof ref,n,k) ||
             !equal("effects",&after,&scsp_dsp,sizeof after,n,k) ||
             !equal("RAM",old_ram,new_ram,sizeof old_ram,n,k)) return 1;
      }
   }
   puts("4096 samples agree, including every slot, stack, effect and sound RAM byte");
   return 0;
}
