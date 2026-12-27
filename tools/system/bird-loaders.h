/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The loaders a card may hold, for a tester's report: LOADERS of
 * kernel/rocknix/provision/offline.py, which test-crashlog-report.sh compares. */
static const struct { unsigned bytes; const char *sum; } loaders[] = {
    { 939008, "bceb0b64704ca33e9a5e345b991b37854a6352bf4e1be4549ed24169b06dee41" },
    { 939008, "87feeab57be5239ff8b52d28d271304896911486a1c283db880b9dbb8c3bff28" },
};
