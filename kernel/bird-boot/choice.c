// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Which kernel to start: /extlinux/extlinux.conf, in the form birdOS's tools
 * write it. One label, one line for each of the four things it names. A file
 * that a person has changed into something else is U-Boot's to read.
 */
#include "boot.h"

/*
 * Moves the trial's word on for this start. TRIAL_NEW: this is the new build's
 * try. TRIAL_AFTER: the start right after it, so a count of an unfinished start
 * that still stands is the try's and says nothing about the old build.
 */
int trial_step(u32 *word)
{
	if (*word == TRIAL_ARMED) {
		*word = TRIAL_TRIED;
		return TRIAL_NEW;
	}
	if (*word == TRIAL_TRIED) {
		*word = TRIAL_FAILED;
		return TRIAL_AFTER;
	}
	return TRIAL_NONE;
}

static int word(const char **at, const char *end, const char *want)
{
	u32 n = strlen(want);

	if ((u64)(end - *at) <= n || memcmp(*at, want, n) || (*at)[n] != ' ')
		return 0;
	*at += n + 1;
	return 1;
}

static int take(const char *from, const char *end, char *to, u32 room, int path)
{
	u32 n = end - from, i;

	if (*to || !n || n >= room || *from == ' ' || end[-1] == ' ')
		return ODD;
	for (i = 0; i < n; i++)
		/* U-Boot would put a variable in for "$". */
		if (from[i] < ' ' || from[i] > '~' || from[i] == '$' || from[i] == '\\' ||
		    (path && from[i] == ' '))
			return ODD;
	if (path && *from != '/')
		return ODD;
	memcpy(to, from, n);
	to[n] = 0;
	return OK;
}

int choice_parse(const char *text, u32 bytes, struct choice *choice)
{
	const char *at = text, *stop = text + bytes, *end;
	char label[64] = "", preferred[64] = "", ignored[64];
	int err = OK;

	memset(choice, 0, sizeof(*choice));
	for (; at < stop; at = end + 1) {
		for (end = at; end < stop && *end != '\n'; end++)
			;
		while (at < end && *at == ' ')
			at++;
		if (at == end)
			continue;
		ignored[0] = 0;
		if (word(&at, end, "DEFAULT"))
			err = take(at, end, preferred, sizeof(preferred), 0);
		else if (word(&at, end, "PROMPT") || word(&at, end, "TIMEOUT"))
			err = take(at, end, ignored, sizeof(ignored), 0) || strcmp(ignored, "0") ? ODD : OK;
		else if (word(&at, end, "LABEL"))
			err = take(at, end, label, sizeof(label), 0);
		else if (!label[0])
			err = ODD;
		else if (word(&at, end, "LINUX"))
			err = take(at, end, choice->kernel, sizeof(choice->kernel), 1);
		else if (word(&at, end, "INITRD"))
			err = take(at, end, choice->archive, sizeof(choice->archive), 1);
		else if (word(&at, end, "FDT"))
			err = take(at, end, choice->tree, sizeof(choice->tree), 1);
		else if (word(&at, end, "APPEND"))
			err = take(at, end, choice->arguments, sizeof(choice->arguments), 0);
		else
			err = ODD;
		if (err)
			return err;
	}
	if (!choice->kernel[0] || !choice->archive[0] || !choice->tree[0] || !choice->arguments[0] ||
	    (preferred[0] && strcmp(preferred, label)))
		return ODD;
	return OK;
}
