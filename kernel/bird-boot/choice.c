// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Which kernel to start: /extlinux/extlinux.conf, in the form birdOS's tools
 * write it. One label, one line for each of the four things it names. A file
 * that a person has changed into something else is U-Boot's to read.
 */
#include "boot.h"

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

/* Only the line that names the kernel. The first part of two needs no more, so it knows no more. */
int choice_kernel(const char *text, u32 bytes, char path[256])
{
	const char *at = text, *stop = text + bytes, *end;

	for (path[0] = 0; at < stop; at = end + 1) {
		for (end = at; end < stop && *end != '\n'; end++)
			;
		while (at < end && *at == ' ')
			at++;
		if (word(&at, end, "LINUX"))
			return take(at, end, path, 256, 1);
	}
	return ODD;
}

/* Does the word stand in the text on its own, as in the line for Linux? */
bool choice_word(const char *text, u32 bytes, const char *word)
{
	u32 i, n;

	for (i = 0; i < bytes; i++) {
		if (i && text[i - 1] != ' ' && text[i - 1] != '\t')
			continue;
		for (n = 0; word[n] && i + n < bytes && text[i + n] == word[n]; n++)
			;
		if (!word[n] && (i + n == bytes || text[i + n] == ' ' || text[i + n] == '\t' || text[i + n] == '\n' || text[i + n] == '\r'))
			return true;
	}
	return false;
}

/*
 * choice_kernel() found no kernel. Does the text speak of one all the same, as
 * U-Boot might read it: other capitals, KERNEL, line ends of Windows? Such a
 * selector is a person's and U-Boot's. One without the word is only damaged.
 */
bool choice_edited(const char *text, u32 bytes)
{
	static const char words[2][8] = { "linux", "kernel" };
	u32 i, k, n;

	for (i = 0; i < bytes; i++)
		for (k = 0; k < 2; k++) {
			for (n = 0; words[k][n] && i + n < bytes && (text[i + n] | 0x20) == words[k][n]; n++)
				;
			if (!words[k][n])
				return true;
		}
	return false;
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
