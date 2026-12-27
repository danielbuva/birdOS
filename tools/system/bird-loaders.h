/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The loaders a card may hold, for a tester's report: LOADERS of
 * kernel/rocknix/provision/offline.py, which test-crashlog-report.sh compares. */
static const struct { unsigned bytes; const char *sum; } loaders[] = {
    { 474169, "fe50103b9e5451875f488a170a6508d8683b6801301a00d545133c8c8c7ebafe" },
    { 475136, "3b970cbb6ebb0bb0aaa7d7e510abffc2ac42d065f474602574c4916d460da448" },
    { 475136, "3fa224016e3442a5b037fbf23c6a7c064ac5dfd444d54964b008344a8acd2533" },
    { 579072, "1c9d2aa601d868af8b53c67a88ac4a32206d88e1608071bdb2739e9d75f40761" },
    { 939008, "87feeab57be5239ff8b52d28d271304896911486a1c283db880b9dbb8c3bff28" },
    { 939008, "bceb0b64704ca33e9a5e345b991b37854a6352bf4e1be4549ed24169b06dee41" },
    { 943616, "43ded73e08f6886649e0d983d67115470909f9ed4c7f935b06f625486389a83b" },
};
