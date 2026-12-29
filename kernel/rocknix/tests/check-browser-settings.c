/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Only the two files in the test's temporary home. No browser engine. */
#include <glib.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static double zoom = 1;
static bool block = true, keep, scripts = true;
static GPtrArray *kept;
#include "kept.h"

int main(int argc, char **argv)
{
    if (argc != 2 || setenv("HOME", argv[1], 1))
        return 2;
    load_settings();
    if (keep_said)
        puts(keep ? "on" : "off");
    zoom = 1.5;
    save_settings();
    load_pages();
    save_pages();
    g_ptr_array_free(kept, true);
    return 0;
}
