/* SPDX-License-Identifier: GPL-2.0-or-later */
ENTRY(_start)
SECTIONS {
    . = 0x08000000;
    .text : { KEEP(*(.gba_header)) *(.text.entry) *(.text*) *(.rodata*) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.attributes*) *(.comment*) *(.note*) }
}
