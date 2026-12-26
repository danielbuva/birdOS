/* SPDX-License-Identifier: GPL-2.0-or-later */
SECTIONS {
  . = 0x02000000;
  .start : { *(.start) }
  .text : { *(.text*) *(.rodata*) *(.data*) }
  .bss : { *(.bss*) }
  /DISCARD/ : { *(.ARM*) *(.comment) *(.note*) }
}
