// SPDX-License-Identifier: GPL-2.0-or-later
/* The kernel calls a game makes all the time, one after the other, as PID 1 of
 * the emulated board. With -icount shift=0 its clock counts instructions, so
 * two kernels can be compared call by call. Real counts of work, not times on
 * a handheld. docs/BOOT_TECHNIQUES.md#a-smaller-kernel-from-the-compiler
 */
#define _GNU_SOURCE
#include <drm/drm.h>
#include <drm/panfrost_drm.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <netinet/in.h>
#include <poll.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/eventfd.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/timerfd.h>
#include <time.h>
#include <unistd.h>

static unsigned char data[1 << 20] __attribute__((aligned(4096)));
static int pair[2], udp[2], epoll, event, timer, button, watch, file, disk, card, gpu;

static long long now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000ll + t.tv_nsec;
}

static int press(void)
{
    static int down;
    struct input_event e[2] = {{.type = EV_KEY, .code = BTN_SOUTH, .value = down ^= 1}, {.type = EV_SYN}}, got[4];
    struct pollfd p = {watch, POLLIN, 0};
    return write(button, e, sizeof e) != sizeof e || poll(&p, 1, 1000) != 1 || read(watch, got, sizeof got) != sizeof e;
}
static int message(void)
{
    char room[CMSG_SPACE(sizeof(int))] = {0};
    struct iovec v = {data, 256};
    struct msghdr m = {.msg_iov = &v, .msg_iovlen = 1, .msg_control = room, .msg_controllen = sizeof room};
    struct cmsghdr *c = CMSG_FIRSTHDR(&m);
    c->cmsg_level = SOL_SOCKET, c->cmsg_type = SCM_RIGHTS, c->cmsg_len = CMSG_LEN(sizeof(int));
    memcpy(CMSG_DATA(c), &event, sizeof event);
    if (sendmsg(pair[0], &m, 0) != 256 || recvmsg(pair[1], &m, 0) != 256) return 1;
    int fd;
    memcpy(&fd, CMSG_DATA(CMSG_FIRSTHDR(&m)), sizeof fd);
    return close(fd);
}
static int wake(void)
{
    uint64_t one = 1;
    struct epoll_event e[4];
    return write(event, &one, 8) != 8 || epoll_wait(epoll, e, 4, 1000) != 1 || read(event, &one, 8) != 8;
}
static int alarm_(void)
{
    struct itimerspec t = {.it_value.tv_nsec = 1};
    uint64_t n;
    return timerfd_settime(timer, 0, &t, NULL) || read(timer, &n, 8) != 8;
}
static int packet(void) { return send(udp[0], data, 1400, 0) != 1400 || recv(udp[1], data, 1400, 0) != 1400; }
static int cached(void) { return pread(file, data, 65536, 0) <= 0; }
static int direct(void) { static off_t at; at += 65536; return pread(disk, data, 65536, at) != 65536; }
static int status(void) { int fd = open("/flash/SYSTEM", O_RDONLY | O_CLOEXEC); return fd < 0 || close(fd); }
static int screen(void) { struct drm_get_cap c = {.capability = DRM_CAP_PRIME}; return ioctl(card, DRM_IOCTL_GET_CAP, &c); }
static int buffer(void)
{
    struct drm_panfrost_create_bo b = {.size = 65536};
    if (ioctl(gpu, DRM_IOCTL_PANFROST_CREATE_BO, &b)) return 1;
    struct drm_panfrost_mmap_bo m = {.handle = b.handle};
    struct drm_prime_handle h = {.handle = b.handle, .flags = DRM_CLOEXEC | DRM_RDWR};
    if (ioctl(gpu, DRM_IOCTL_PANFROST_MMAP_BO, &m) || ioctl(gpu, DRM_IOCTL_PRIME_HANDLE_TO_FD, &h)) return 1;
    char *p = mmap(NULL, 65536, PROT_READ | PROT_WRITE, MAP_SHARED, gpu, m.offset);
    if (p == MAP_FAILED) return 1;
    for (int i = 0; i < 65536; i += 4096) p[i] = 1;
    struct drm_gem_close c = {.handle = b.handle};
    return munmap(p, 65536) || close(h.fd) || ioctl(gpu, DRM_IOCTL_GEM_CLOSE, &c);
}

static void run(const char *name, int (*call)(void), int times)
{
    for (int i = 0; i < 20; i++) if (call()) { printf("CALL %s does not work here\n", name); return; }
    long long best = 1ll << 62;
    for (int k = 0; k < 5; k++) {
        long long t = now();
        for (int i = 0; i < times; i++) call();
        t = now() - t;
        if (t < best) best = t;
    }
    printf("CALL %s %lld\n", name, best / times);
}

int main(void)
{
    mkdir("/proc", 0755), mkdir("/sys", 0755), mkdir("/dev", 0755), mkdir("/flash", 0755);
    mount("proc", "/proc", "proc", 0, NULL), mount("sys", "/sys", "sysfs", 0, NULL), mount("dev", "/dev", "devtmpfs", 0, NULL);
    int console = open("/dev/ttyS0", O_RDWR);
    dup2(console, 1);
    setvbuf(stdout, NULL, _IOLBF, 0);
    cpu_set_t one;
    CPU_ZERO(&one);
    CPU_SET(1, &one);
    sched_setaffinity(0, sizeof one, &one);
    sleep(2);
    printf("mount %d\n", mount("/dev/mmcblk0p1", "/flash", "vfat", MS_RDONLY, NULL));
    button = open("/dev/uinput", O_RDWR);
    struct uinput_setup u = {.name = "play-calls", .id.bustype = BUS_VIRTUAL};
    ioctl(button, UI_SET_EVBIT, EV_KEY), ioctl(button, UI_SET_KEYBIT, BTN_SOUTH), ioctl(button, UI_DEV_SETUP, &u), ioctl(button, UI_DEV_CREATE);
    char name[64] = "";
    for (int i = 20; i-- > 0;) {
        char path[32];
        snprintf(path, sizeof path, "/dev/input/event%d", i);
        if ((watch = open(path, O_RDONLY | O_NONBLOCK)) < 0) continue;
        ioctl(watch, EVIOCGNAME(sizeof name), name);
        if (!strcmp(name, "play-calls")) break;
        close(watch);
    }
    socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, pair);
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(4000), .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    int s = socket(AF_INET, SOCK_DGRAM, 0);
    struct { char name[16]; short flags; char rest[22]; } r = {"lo", 0x41, {0}};
    ioctl(s, 0x8914, &r);
    udp[0] = s, udp[1] = socket(AF_INET, SOCK_DGRAM, 0);
    bind(udp[1], (void *)&a, sizeof a), connect(udp[0], (void *)&a, sizeof a);
    event = eventfd(0, EFD_CLOEXEC), timer = timerfd_create(CLOCK_MONOTONIC, 0), epoll = epoll_create1(0);
    struct epoll_event e = {.events = EPOLLIN};
    epoll_ctl(epoll, EPOLL_CTL_ADD, event, &e);
    file = open("/flash/e.dtb", O_RDONLY), disk = open("/dev/mmcblk0p2", O_RDONLY | O_DIRECT);
    card = open("/dev/dri/card1", O_RDWR), gpu = open("/dev/dri/renderD128", O_RDWR);
    run("button-event", press, 500), run("wayland-message", message, 500), run("event-wait", wake, 500);
    run("timer", alarm_, 500), run("udp-packet", packet, 500), run("file-cached-48k", cached, 200);
    run("card-read-64k", direct, 50), run("file-open", status, 300), run("screen-ioctl", screen, 1000), run("gpu-buffer", buffer, 100);
    puts("CALL end");
    fflush(stdout);
    sync();
    reboot(RB_POWER_OFF);
    return 0;
}
