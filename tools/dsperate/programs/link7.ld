/* SPDX-License-Identifier: GPL-2.0-or-later */
ENTRY(_start)
SECTIONS {
 . = 0x03800000;
 .text : { KEEP(*(.start)) *(.text .text.*) }
 .rodata : { *(.rodata .rodata.*) }
 .data : { *(.data .data.*) }
 .bss (NOLOAD) : ALIGN(4) { __bss_start = .; *(.bss .bss.* COMMON); . = ALIGN(4); __bss_end = .; }
 ASSERT(__bss_end < 0x0380e000, "ARM7 data overlaps stack")
 /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
