/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef __BIRD_PANEL_HOOK_H
#define __BIRD_PANEL_HOOK_H
#include <stdbool.h>

/* birdOS: see board/sunxi/bird-panel-hook.c. U-Boot proper only. */
#if defined(CONFIG_ARCH_SUNXI) && !defined(CONFIG_XPL_BUILD)
bool bird_panel_start(const void *fdt);
void bird_panel_poll(void);
void bird_panel_fdt(void *blob);
int bird_panel_result(void *cells);
#else
static inline void bird_panel_poll(void) {}
static inline void bird_panel_fdt(void *blob) {}
#endif

#endif
