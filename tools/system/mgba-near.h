/* Work RAM and cartridge reads without leaving the instruction loop, as gba/memory.c would do them.
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */
#ifndef ARM_NEAR_H
#define ARM_NEAR_H

#include <mgba/internal/arm/arm.h>
#include <mgba/internal/gba/gba.h>

static inline __attribute__((always_inline)) uint8_t* ARMWorkRAM(struct GBA* gba, uint32_t address, unsigned size, int* wait) {
	if ((address >> 24) == GBA_REGION_IWRAM) {
		return (uint8_t*) gba->memory.iwram + (address & (GBA_SIZE_IWRAM - size));
	}
	if ((address >> 24) == GBA_REGION_EWRAM) {
		*wait += size == 4 ? gba->memory.waitstatesNonseq32[GBA_REGION_EWRAM] : gba->memory.waitstatesNonseq16[GBA_REGION_EWRAM];
		return (uint8_t*) gba->memory.wram + (address & (GBA_SIZE_EWRAM - size));
	}
	return NULL;
}

// A save chip or a card reader can answer in the last region
static inline __attribute__((always_inline)) uint8_t* ARMCartridge(struct GBA* gba, uint32_t address, unsigned size, int* wait) {
	unsigned region = address >> 24;
	uint32_t offset = address & (GBA_SIZE_ROM0 - size);
	if (region - GBA_REGION_ROM0 < GBA_REGION_ROM2_EX - GBA_REGION_ROM0 && offset < gba->memory.romSize) {
		*wait += size == 4 ? gba->memory.waitstatesNonseq32[region] : gba->memory.waitstatesNonseq16[region];
		return (uint8_t*) gba->memory.rom + offset;
	}
	return NULL;
}

// The wait, less what the cartridge can fetch ahead meanwhile. Longer sums are left to memory.c.
static inline __attribute__((always_inline)) int32_t ARMWorkStall(struct ARMCore* cpu, struct GBA* gba, uint32_t pc, int32_t wait) {
	struct GBAMemory* memory = &gba->memory;
	if (memory->activeRegion < GBA_REGION_ROM0 || !memory->prefetch) {
		return wait;
	}
	int32_t s = cpu->memory.activeSeqCycles16;
	uint32_t dist = memory->lastPrefetchedPc - pc;
	uint32_t ahead = dist < 16 ? dist & 14 : 0;
	if (wait > s + 1) {
		if (s != 1) {
			cpu->gprs[ARM_PC] = pc;
			return cpu->memory.stall(cpu, wait);
		}
		uint32_t total = (ahead >> 1) + (wait - 2);
		uint32_t end = total < 7 ? total : 7;
		memory->lastPrefetchedPc = pc + WORD_SIZE_THUMB * end;
		return s - (int32_t) cpu->memory.activeNonseqCycles16 + (int32_t) (total - end);
	}
	memory->lastPrefetchedPc = pc + ahead;
	return s - (int32_t) cpu->memory.activeNonseqCycles16;
}

#endif
