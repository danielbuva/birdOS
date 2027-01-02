/* SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include <stdint.h>
#include <string.h>
#include <stdio.h>
unsigned long calls[3], lengths[3];
int measuring;
size_t __real_strlen(const char *s);
char *__real_strrchr(const char *s, int c);
int __real_strcasecmp(const char *a, const char *b);
size_t __wrap_strlen(const char *s) {size_t n=__real_strlen(s);if(measuring){calls[0]++;lengths[0]+=n+1;}return n;}
char *__wrap_strrchr(const char *s,int c) {if(measuring){calls[1]++;lengths[1]+=__real_strlen(s)+1;}return __real_strrchr(s,c);}
int __wrap_strcasecmp(const char *a,const char *b) {if(measuring)calls[2]++;return __real_strcasecmp(a,b);}
