/* SPDX-License-Identifier: GPL-2.0-or-later */
ENTRY(_start)
SECTIONS {
 . = 0x02000000;
 .text : { KEEP(*(.start)) *(.text .text.*) }
 .itcm_blob : ALIGN(4) {
   __itcm_src_start = .; KEEP(*(.itcmtext)); . = ALIGN(4); __itcm_src_end = .;
 }
 .rodata : { *(.rodata .rodata.*) }
 .data : { *(.data .data.*) }
 .bss (NOLOAD) : ALIGN(4) { __bss_start = .; *(.bss .bss.* COMMON); . = ALIGN(4); __bss_end = .; }
 /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
