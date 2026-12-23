/* SPDX-License-Identifier: GPL-2.0-or-later */
ENTRY(_start)
SECTIONS
{
	. = BASE;
	.text : { *(.start) *(.text .text.*) }
	.rodata : { *(.rodata.map) *(.rodata .rodata.*) }
	.data : { *(.data .data.*) . = ALIGN(64); }
	image_end = .;
	image_bytes = . - BASE;
	/* BL31 has read the device tree that the first stage put here. */
	.bss (NOLOAD) : { bss_start = .; *(.bss .bss.* COMMON) . = ALIGN(16); bss_end = .; }
	.noinit (NOLOAD) : { *(.noinit) }
	. = ALIGN(16);
	. += 0x8000;
	stack_end = .;
	ASSERT(. < 0x4a100000, "bird-boot is too large")
	/DISCARD/ : { *(.note*) *(.comment) *(.eh_frame*) *(.ARM.*) }
}
