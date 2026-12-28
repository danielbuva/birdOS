/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The programs behind Wi-Fi and Multiplayer hold this file's lock from before they touch the
 * radio until they end, and the kernel lets it go when one is killed. The menu has moved on
 * by the time one stops its radio: the next page, and the supervisor before a screen that
 * uses Wi-Fi, wait for that, but not longer than this for one that hangs. */
#define PAGE_OUT_RADIO "/run/bird/page-radio"
#define PAGE_OUT_RADIO_MS 20000
