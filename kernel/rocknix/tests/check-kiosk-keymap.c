// SPDX-License-Identifier: GPL-2.0-or-later
// The kiosk's short keymap parses, and each of its keys means what it means in the full one.
#include <stdio.h>
#include <xkbcommon/xkbcommon.h>

#include "../stock-root/bird-kiosk-keys.h"

int main(void) {
	struct xkb_context *context = xkb_context_new(XKB_CONTEXT_NO_FLAGS);
	struct xkb_keymap *few = xkb_keymap_new_from_string(context, few_keys,
		XKB_KEYMAP_FORMAT_TEXT_V1, XKB_KEYMAP_COMPILE_NO_FLAGS);
	struct xkb_keymap *all = xkb_keymap_new_from_names(context, NULL,
		XKB_KEYMAP_COMPILE_NO_FLAGS);
	if (!few || !all) {
		printf("%s keymap does not compile\n", few ? "full" : "short");
		return few ? 77 : 1;	/* no xkb-data on this host */
	}
	int keys = 0, wrong = 0;
	for (xkb_keycode_t key = 9; key <= 255; key++) {
		const xkb_keysym_t *mine, *theirs;
		if (!xkb_keymap_key_get_name(few, key))
			continue;
		keys++;
		if (xkb_keymap_key_get_syms_by_level(few, key, 0, 0, &mine) != 1 ||
				xkb_keymap_key_get_syms_by_level(all, key, 0, 0, &theirs) != 1 ||
				*mine != *theirs ||
				xkb_keymap_key_repeats(few, key) != xkb_keymap_key_repeats(all, key)) {
			printf("key %u differs from the full keymap\n", key - 8);
			wrong++;
		}
	}
	return wrong || keys != 13;
}
