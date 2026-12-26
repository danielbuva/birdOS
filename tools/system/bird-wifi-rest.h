/* Wi-Fi left switched on (docs/WIFI.md) rests while the handheld sleeps: the
 * radio only, so it comes back with its services already there.
 *
 * The write to the radio waits in its driver, O_NONBLOCK or not, so a hung
 * radio would hang the sleeper. A process nobody waits for does it. Two of
 * them can be at work after a very short sleep, in either order, so each takes
 * a lock and then writes what is wanted at that moment. */
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <sys/file.h>
#include <sys/wait.h>
#include <unistd.h>

#ifndef WIFI_RFKILL
#define WIFI_RFKILL "/dev/rfkill"
#define WIFI_RESTING "/run/bird/wifi-resting" /* there: the radio is to rest */
#define WIFI_REST_LOCK "/run/bird/wifi-rest.lock"
#endif

static void wifi_radio_wanted(bool resting)
{
    if (resting) {
        int fd = open(WIFI_RESTING, O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
        if (fd >= 0)
            close(fd);
    } else {
        unlink(WIFI_RESTING);
    }
    pid_t pid = fork();
    if (!pid) {
        if (fork())
            _exit(0);
        /* None of the sleeper's files: its owner lock must not live on here. */
        close_range(3, ~0U, 0);
        int lock = open(WIFI_REST_LOCK, O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
        if (lock >= 0)
            (void)!flock(lock, LOCK_EX);
        /* struct rfkill_event: all wireless LAN radios, soft-blocked or not. */
        const struct { uint32_t index; uint8_t type, op, soft, hard; } event =
            { 0, 1, 3, access(WIFI_RESTING, F_OK) == 0, 0 };
        int fd = open(WIFI_RFKILL, O_WRONLY | O_CLOEXEC);
        if (fd < 0 || write(fd, &event, sizeof(event)) != sizeof(event))
            _exit(1);
        _exit(0);
    }
    if (pid > 0)
        waitpid(pid, NULL, 0);
}
