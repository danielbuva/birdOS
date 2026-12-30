/* What the handheld is joined to: its address, and whether that network has a
 * password. For bird-phone and the SSH app (docs/REMOTE_ACCESS.md). */
#ifndef BIRD_WIFI_LINK_H
#define BIRD_WIFI_LINK_H
#include <arpa/inet.h>
#include <dirent.h>
#include <fcntl.h>
#include <ifaddrs.h>
#include <netinet/in.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#ifndef PHONE_NMCLI
#define PHONE_NMCLI "/usr/bin/nmcli"
#endif
#ifndef PHONE_PROFILES
#define PHONE_PROFILES "/storage/.config/NetworkManager/system-connections"
#endif
#ifndef PHONE_DEVICE
#define PHONE_DEVICE "wlan"
#endif

/* Is there a saved Wi-Fi network at all? With uuid: does that one need a password? */
static bool saved_network(const char *uuid, bool *locked)
{
    int folder = open(PHONE_PROFILES, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    DIR *dir = folder < 0 ? NULL : fdopendir(folder);
    bool found = false;
    if (!dir) {
        if (folder >= 0)
            close(folder);
        return false;
    }
    for (struct dirent *entry; !found && (entry = readdir(dir));) {
        char text[4096];
        int fd = entry->d_name[0] == '.' ? -1 : openat(folder, entry->d_name, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
        ssize_t n = fd < 0 ? -1 : read(fd, text, sizeof(text) - 1);
        if (fd >= 0)
            close(fd);
        if (n <= 0)
            continue;
        text[n] = 0;
        found = (strstr(text, "type=wifi") || strstr(text, "type=802-11-wireless")) && (!uuid || strstr(text, uuid));
        if (found && locked)
            *locked = strstr(text, "[wifi-security]") || strstr(text, "[802-11-wireless-security]");
        explicit_bzero(text, sizeof(text));
    }
    closedir(dir);
    return found;
}

static bool wifi_address(char out[INET_ADDRSTRLEN])
{
    struct ifaddrs *all, *one;
    bool found = false;
    if (getifaddrs(&all))
        return false;
    for (one = all; one && !found; one = one->ifa_next)
        if (one->ifa_addr && one->ifa_addr->sa_family == AF_INET && !strncmp(one->ifa_name, PHONE_DEVICE, strlen(PHONE_DEVICE)))
            found = inet_ntop(AF_INET, &((struct sockaddr_in *)(void *)one->ifa_addr)->sin_addr, out, INET_ADDRSTRLEN);
    freeifaddrs(all);
    return found;
}

/* Unknown counts as open: a warning too many is better than one too few. */
static bool wifi_locked(void)
{
    FILE *in = popen(PHONE_NMCLI " -t -f TYPE,UUID connection show --active 2>/dev/null", "re");
    char line[160];
    bool locked = false;
    while (in && fgets(line, sizeof(line), in)) {
        char *uuid = strrchr(line, ':');
        if (!uuid || !strstr(line, "wireless"))
            continue;
        uuid[strcspn(uuid, "\n")] = 0;
        saved_network(uuid + 1, &locked);
    }
    if (in)
        pclose(in);
    return locked;
}

#endif
