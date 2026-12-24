/* SPDX-License-Identifier: GPL-2.0-or-later */
ENTRY(_start)
SECTIONS
{
	. = BASE;
	.text : { *(.start) *(.text .text.*) }
	.rodata : { *(.rodata.map) *(.rodata .rodata.*) }
	/*
	 * The first stage reads the device tree to the next 64 bytes and moves it
	 * down to our end if that worked. Were the two the same place, a failed
	 * read could leave a damaged tree there. The zeros stay if it failed.
	 */
	.data : { *(.data .data.*) . = ALIGN(64); QUAD(0) }
	image_end = .;
	image_bytes = . - BASE;
	/* BL31 has read the device tree that the first stage put here. */
	.bss (NOLOAD) : { . = ALIGN(16); bss_start = .; *(.bss .bss.* COMMON) . = ALIGN(16); bss_end = .; }
	.noinit (NOLOAD) : { *(.noinit) }
	. = ALIGN(16);
	. += 0x8000;
	second_stack_end = .;
	. += 0x8000;
	stack_end = .;
	ASSERT(. < 0x4a100000, "bird-boot is too large")
	/DISCARD/ : { *(.note*) *(.comment) *(.eh_frame*) *(.ARM.*) }
}
