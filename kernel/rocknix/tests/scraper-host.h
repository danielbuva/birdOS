/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Linux calls in the scraper's unused screen and service entry points. */
#ifdef __APPLE__
#define pipe2(a, b) pipe(a)
#define eventfd(a, b) (-1)
#define SYS_ioprio_set 0
#define sched_setscheduler(a, b, c) ((void)0)
#define st_mtim st_mtimespec
#define explicit_bzero(b, n) memset((b), 0, (n))
#define SOCK_NONBLOCK 0
#define SOCK_CLOEXEC 0
#endif
