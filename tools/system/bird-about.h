// SPDX-License-Identifier: GPL-2.0-or-later
/* Snapshot only when About opens. No services, mounts or writes. */
#ifndef BIRD_ABOUT_H
#define BIRD_ABOUT_H
#ifdef BIRD_CONTRACT_HEADER
#include BIRD_CONTRACT_HEADER
#endif
#include <dirent.h>
#include <unistd.h>
#include <errno.h>
#include <inttypes.h>
#include <stdint.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/sysmacros.h>
#include <sys/utsname.h>
#include <ifaddrs.h>
#include <arpa/inet.h>
#include <netinet/in.h>

struct about_fact { const char *key; char value[64]; };
struct about_snapshot { struct about_fact facts[32]; int count; };

static void about_add(struct about_snapshot *s, const char *key, const char *value)
{
    if (!*value || strlen(value) > 48 || strpbrk(value,"\r\n\t") ||
        s->count >= (int)(sizeof(s->facts) / sizeof(s->facts[0]))) return;
    s->facts[s->count].key = key;
    strcpy(s->facts[s->count++].value, value);
}
static bool about_path(char *out, size_t room, const char *root, const char *path)
{
    int n = snprintf(out, room, "%s%s", root, path);
    return n >= 0 && (size_t)n < room;
}
static bool about_read(const char *root, const char *path, char *out, size_t room)
{
    char filename[512];
    if (!about_path(filename, sizeof(filename), root, path)) return false;
    FILE *file = fopen(filename, "rb");
    if (!file) return false;
    size_t n = fread(out, 1, room - 1, file);
    bool complete = !ferror(file) && (n < room - 1 || fgetc(file) == EOF);
    fclose(file);
    if (!complete || !n) return false;
    while (n && (out[n-1] == '\n' || out[n-1] == '\r' || out[n-1] == 0)) n--;
    out[n] = 0;
    return n > 0;
}
static bool about_number(const char *root, const char *path, uint64_t *value)
{
    char buf[64], *end;
    if (!about_read(root, path, buf, sizeof(buf)) || buf[0] < '0' || buf[0] > '9') return false;
    errno = 0;
    uint64_t n = strtoull(buf, &end, 10);
    if (errno || *end) return false;
    *value = n;
    return true;
}
static void about_size(struct about_snapshot *s, const char *key, uint64_t bytes)
{
    char value[64];
    if (bytes >= (1ull << 30))
        snprintf(value, sizeof(value), "%" PRIu64 ".%01" PRIu64 " GiB",
                 (uint64_t)(bytes >> 30), (uint64_t)((bytes & ((1ull << 30)-1))*10 >> 30));
    else snprintf(value, sizeof(value), "%" PRIu64 " MiB", (uint64_t)(bytes >> 20));
    about_add(s, key, value);
}
static bool about_card_path(const char *link, int slot)
{
    return strstr(link, slot == 1 ? "/4020000.mmc/" : "/4022000.mmc/") != NULL;
}
typedef bool (*about_free_reader)(const char *, const char *, unsigned, unsigned, uint64_t *);
static bool about_space(const char *root, const char *place, unsigned maj, unsigned min, uint64_t *bytes)
{
    char full[512]; struct stat st; struct statvfs v;
    if (*root || !about_path(full,sizeof(full),root,place) || stat(full,&st) ||
        major(st.st_dev)!=maj || minor(st.st_dev)!=min || statvfs(full,&v) ||
        !v.f_frsize || v.f_bavail>UINT64_MAX/v.f_frsize) return false;
    *bytes=(uint64_t)v.f_bavail*v.f_frsize;
    return true;
}
static void about_cards(struct about_snapshot *s, const char *root, about_free_reader read_free)
{
    char folder[512], path[320], full[512], link[512];
    if (!about_path(folder, sizeof(folder), root, "/sys/class/block")) return;
    DIR *dir = opendir(folder);
    if (!dir) return;
    struct dirent *entry;
    uint64_t total[2] = {0}, free_bytes[2] = {0};
    bool have_free[2] = {false,false};
    while ((entry = readdir(dir))) {
        const char *name = entry->d_name;
        if (strncmp(name, "mmcblk", 6) || !name[6] ||
            strspn(name+6, "0123456789") != strlen(name+6) || strlen(name)>24) continue;
        snprintf(path, sizeof(path), "/sys/class/block/%s", name);
        if (!about_path(full, sizeof(full), root, path)) continue;
        ssize_t n = readlink(full, link, sizeof(link)-1);
        if (n <= 0 || n == (ssize_t)sizeof(link)-1) continue;
        link[n] = 0;
        int slot = about_card_path(link, 1) ? 0 : about_card_path(link, 2) ? 1 : -1;
        if (slot < 0) continue;
        uint64_t sectors;
        snprintf(path, sizeof(path), "/sys/class/block/%s/size", name);
        if (about_number(root, path, &sectors) && sectors <= UINT64_MAX/512)
            total[slot] = sectors*512;
    }
    closedir(dir);
    /* Only mounted data filesystems, never the fallback directory on the OS.
       Count distinct block-device mounts, not views or bind mounts. */
    if (about_path(full, sizeof(full), root, "/proc/self/mountinfo")) {
        FILE *mounts = fopen(full, "r");
        char *line = NULL; size_t room = 0;
        unsigned seen_major[32], seen_minor[32], seen = 0;
        while (mounts && getline(&line, &room, mounts) >= 0) {
            unsigned maj, min; char place[256];
            if (sscanf(line, "%*u %*u %u:%u %*255s %255s", &maj, &min, place) != 3) continue;
            int slot = !strcmp(place, "/run/bird-data") ? 0 :
                !strncmp(place, "/run/bird/second/card", 21) &&
                place[21] && strspn(place+21,"0123456789")==strlen(place+21) ? 1 : -1;
            if (slot < 0 || !total[slot]) continue;
            snprintf(path, sizeof(path), "/sys/dev/block/%u:%u", maj, min);
            if (!about_path(full, sizeof(full), root, path)) continue;
            ssize_t n = readlink(full, link, sizeof(link)-1);
            if (n <= 0 || n == (ssize_t)sizeof(link)-1) continue;
            link[n] = 0;
            if (!about_card_path(link,slot+1)) continue;
            bool duplicate = false;
            for (unsigned i=0;i<seen;i++) if (seen_major[i]==maj && seen_minor[i]==min) duplicate=true;
            if (duplicate || seen==32 || !about_path(full,sizeof(full),root,place)) continue;
            uint64_t bytes;
            if (!read_free(root,place,maj,min,&bytes)) continue;
            if (bytes > total[slot] || free_bytes[slot]>total[slot]-bytes) continue;
            seen_major[seen]=maj; seen_minor[seen++]=min;
            free_bytes[slot]+=bytes; have_free[slot]=true;
        }
        free(line);
        if (mounts) fclose(mounts);
    }
    for (int slot=0;slot<2;slot++) if (total[slot]) {
        about_size(s,slot?"TF SLOT 2":"TF SLOT 1",total[slot]);
        if (have_free[slot]) about_size(s,slot?"TF SLOT 2 DATA FREE":"TF SLOT 1 DATA FREE",free_bytes[slot]);
    }
}
static void about_local_ip(struct about_snapshot *s)
{
    /* Local interface snapshot only; never starts the radio or contacts a host. */
    struct ifaddrs *all;
    if (getifaddrs(&all)) return;
    for (struct ifaddrs *a=all; a; a=a->ifa_next) {
        char ip[INET_ADDRSTRLEN];
        if (!strcmp(a->ifa_name,"wlan0") && a->ifa_addr && a->ifa_addr->sa_family==AF_INET &&
            inet_ntop(AF_INET,&((struct sockaddr_in *)a->ifa_addr)->sin_addr,ip,sizeof(ip))) {
            about_add(s,"WI-FI IP ADDRESS",ip);
            break;
        }
    }
    freeifaddrs(all);
}
static void about_collect(struct about_snapshot *s, const char *root, about_free_reader read_free)
{
    char buf[8192], value[64]; uint64_t n, full, design;
    if (about_read(root,"/proc/device-tree/model",value,sizeof(value))) {
        about_add(s,"MODEL",value);
#if defined(BIRD_CONTRACT_HEADER) && BIRD_DEVICE_FB_WIDTH == 640
        if (!strcmp(value, BIRD_DEVICE_MODEL)) {
            about_add(s,"PROCESSOR","H700 / Cortex-A53");
            about_add(s,"GRAPHICS","Mali-G31");
            about_add(s,"SCREEN SIZE","3.5 in / 640 x 480");
        }
#else
        /* The RG34XX-SP and its revised screen (two device trees, one handheld). */
        if (!strcmp(value,"Anbernic RG34XX-SP") || !strcmp(value,"Anbernic RG SP")) {
            about_add(s,"PROCESSOR","H700 / Cortex-A53");
            about_add(s,"GRAPHICS","Mali-G31");
            about_add(s,"SCREEN SIZE","3.4 in / 720 x 480");
        }
#endif
    }
    if (about_read(root,"/usr/lib/os-release",buf,sizeof(buf))) {
        for (char *line=strtok(buf,"\n");line;line=strtok(NULL,"\n"))
            if (!strncmp(line,"VERSION_ID=",11)) { about_add(s,"VERSION",line+11); break; }
    }
    /* A reproducible-build timestamp is not a device build date. */
    if (!*root) {
        struct utsname u;
        if (!uname(&u)) about_add(s,"KERNEL VERSION",u.release);
    } else if (about_read(root,"/proc/sys/kernel/osrelease",value,sizeof(value)))
        about_add(s,"KERNEL VERSION",value);
    if (about_read(root,"/proc/meminfo",buf,sizeof(buf)) && sscanf(buf,"MemTotal: %" SCNu64 " kB",&n)==1 && n<=UINT64_MAX/1024)
        about_size(s,"MEMORY",n*1024);
    if (about_read(root,"/proc/zoneinfo",buf,sizeof(buf))) {
        uint64_t pages=0;
        for (char *line=strtok(buf,"\n");line;line=strtok(NULL,"\n")) {
            while (*line==' ') line++;
            if ((!strncmp(line,"low ",4) || !strncmp(line,"high ",5)) &&
                sscanf(line,"%*s %" SCNu64,&n)==1 && n<=UINT64_MAX-pages) pages+=n;
        }
        if (pages && pages<=UINT64_MAX/4096)
            about_size(s,"RAM RESERVE",((pages+128)/256)<<20);
    }
    about_cards(s,root,read_free);
    if (about_number(root,"/sys/class/power_supply/battery/capacity",&n) && n<=100) {
        snprintf(value,sizeof(value),"%" PRIu64 "%%",n); about_add(s,"BATTERY LEVEL",value);
    }
    if (((about_number(root,"/sys/class/power_supply/battery/charge_full",&full) &&
          about_number(root,"/sys/class/power_supply/battery/charge_full_design",&design)) ||
         (about_number(root,"/sys/class/power_supply/battery/energy_full",&full) &&
          about_number(root,"/sys/class/power_supply/battery/energy_full_design",&design))) &&
        design && full<=UINT64_MAX/100) {
        snprintf(value,sizeof(value),"%" PRIu64 "%%",full*100/design); about_add(s,"BATTERY HEALTH",value);
    } else if (about_read(root,"/sys/class/power_supply/battery/health",value,sizeof(value)) &&
               (!strcmp(value,"Good") || !strcmp(value,"Hot") || !strcmp(value,"Cold") || !strcmp(value,"Dead"))) {
        /* This is the reported condition, not remaining capacity. */
        about_add(s,"BATTERY HEALTH",value);
    }
    if (about_read(root,"/sys/class/power_supply/battery/temp",value,sizeof(value))) {
        char *end; long t=strtol(value,&end,10);
        if (!*end && t>=-1000 && t<=2000) {
            snprintf(value,sizeof(value),"%s%ld.%ld C",t<0?"-":"",labs(t)/10,labs(t)%10);
            about_add(s,"BATTERY TEMPERATURE",value);
        }
    }
    if (*root) {
        if (about_read(root,"/sample-ip",value,sizeof(value))) about_add(s,"WI-FI IP ADDRESS",value);
    } else about_local_ip(s);
    if (about_read(root,"/sys/class/net/wlan0/address",value,sizeof(value))) about_add(s,"WI-FI MAC ADDRESS",value);
    if (about_read(root,"/sys/class/bluetooth/hci0/address",value,sizeof(value))) about_add(s,"BLUETOOTH ADDRESS",value);
    if (about_read(root,"/proc/device-tree/serial-number",value,sizeof(value))) about_add(s,"SERIAL NUMBER",value);
    if (about_read(root,"/proc/uptime",buf,sizeof(buf)) && sscanf(buf,"%" SCNu64,&n)==1) {
        snprintf(value,sizeof(value),"%" PRIu64 "d %02" PRIu64 ":%02" PRIu64 ":%02" PRIu64,n/86400,n/3600%24,n/60%60,n%60);
        about_add(s,"UPTIME",value);
    }
}
#endif
