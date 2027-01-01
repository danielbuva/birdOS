// SPDX-License-Identifier: GPL-2.0-or-later
/* Experiment, off. Build bird-onward and bird-click together. Only the
 * native caller passes a relative state folder with /run as its cwd.
 * In that case it also passes the open /dev directory on descriptor 0.
 * Both can move before bird-click gets its first instruction. */
#ifndef BIRD_CLICK_DEVICE
#define BIRD_CLICK_DEVICE 0
#endif
