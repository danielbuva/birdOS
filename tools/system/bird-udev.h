/* SPDX-License-Identifier: GPL-3.0-or-later */
/* birdOS: the event devices that have a property, in libudev's order.
 *
 * libudev's own search opens the folder, the uevent file and the record of
 * every device below /sys/class/input. A start searches five times, which came
 * to 1,500 opened files. bird-dev has already written the answer into one small
 * record for each device, so read those, and ask libudev only for the matches. */
#ifndef BIRD_UDEV_H
#define BIRD_UDEV_H

#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

#include <libudev.h>

#define BIRD_UDEV_MOST 64

static inline bool bird_udev_has(dev_t number, const char *property)
{
   char path[64], line[64], record[4096];
   ssize_t size;
   int fd;
   snprintf(path, sizeof(path), "/run/udev/data/c%u:%u",
         major(number), minor(number));
   if ((fd = open(path, O_RDONLY | O_CLOEXEC)) < 0)
      return false;
   record[0] = '\n';
   size      = read(fd, record + 1, sizeof(record) - 2);
   close(fd);
   if (size <= 0)
      return false;
   record[size + 1] = '\0';
   snprintf(line, sizeof(line), "\nE:%s=1\n", property);
   return strstr(record, line) != NULL;
}

/* Every event device, or those whose record says property=1. Sorted by their
 * path in /sys like libudev's list: the order decides who is player one.
 * The caller gives each device back with udev_device_unref. */
static inline unsigned bird_udev_find(struct udev *udev, const char *property,
      struct udev_device *found[BIRD_UDEV_MOST])
{
   struct dirent *entry;
   unsigned count = 0;
   DIR *dir       = opendir("/dev/input");
   if (!dir)
      return 0;
   while (count < BIRD_UDEV_MOST && (entry = readdir(dir)))
   {
      char path[sizeof(entry->d_name) + 16];
      struct stat st;
      struct udev_device *dev;
      const char *name;
      unsigned at;
      if (strncmp(entry->d_name, "event", 5))
         continue;
      snprintf(path, sizeof(path), "/dev/input/%s", entry->d_name);
      if (     stat(path, &st)
            || (property && !bird_udev_has(st.st_rdev, property))
            || !(dev = udev_device_new_from_devnum(udev, 'c', st.st_rdev)))
         continue;
      if (!(name = udev_device_get_syspath(dev)))
      {
         udev_device_unref(dev);
         continue;
      }
      for (at = count++; at && strcmp(
               udev_device_get_syspath(found[at - 1]), name) > 0; at--)
         found[at] = found[at - 1];
      found[at] = dev;
   }
   closedir(dir);
   return count;
}

#endif
