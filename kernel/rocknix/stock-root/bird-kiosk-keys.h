// SPDX-License-Identifier: GPL-2.0-or-later
/* The full keymap is 65 KB of text. Compiling it takes about 17 ms on this
 * device, and every program that connects parses it again before its window.
 * The keys of the handheld itself, and a headset's, need only these lines. */
static const char few_keys[] =
	"xkb_keymap {"
	"xkb_keycodes { minimum = 8; maximum = 255;"
	" <MUTE> = 121; <VOL-> = 122; <VOL+> = 123; <POWR> = 124; <NEXT> = 171;"
	" <TOGL> = 172; <PREV> = 173; <STOP> = 174; <REWD> = 176; <PLYC> = 208;"
	" <PAUS> = 209; <PLAY> = 215; <FFWD> = 216; };"
	"xkb_types { type \"ONE_LEVEL\" { modifiers = none; }; };"
	"xkb_compatibility { };"
	"xkb_symbols {"
	" key <MUTE> { [ XF86AudioMute ] };"
	" key <VOL-> { [ XF86AudioLowerVolume ] };"
	" key <VOL+> { [ XF86AudioRaiseVolume ] };"
	" key <POWR> { [ XF86PowerOff ] };"
	" key <NEXT> { [ XF86AudioNext ] };"
	" key <TOGL> { [ XF86AudioPlay ] };"
	" key <PREV> { [ XF86AudioPrev ] };"
	" key <STOP> { [ XF86AudioStop ] };"
	" key <REWD> { [ XF86AudioRewind ] };"
	" key <PLYC> { [ XF86AudioPlay ] };"
	" key <PAUS> { [ XF86AudioPause ] };"
	" key <PLAY> { [ XF86AudioPlay ] };"
	" key <FFWD> { [ XF86AudioForward ] };"
	"}; };";
