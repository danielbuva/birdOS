/* Preload for check-pairs.py. Stop the real frontend just before the Nth
 * file change under one directory, as a power cut would. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

static int seen, quitting, syncing_battery;

static void step(const char *name, const char *path)
{
   const char *root = getenv("CHECK_ROOT"), *log = getenv("CHECK_LOG");
   const char *stop = getenv("CHECK_STOP");
   char line[4200];
   int n, fd;
   static int (*real_open)(const char*, int, ...);
   if (!root || !path || strncmp(path, root, strlen(root)))
      return;
   n = __atomic_add_fetch(&seen, 1, __ATOMIC_SEQ_CST);
   if (!real_open)
      real_open = (int(*)(const char*, int, ...))dlsym(RTLD_NEXT, "open");
   if (log && (fd = real_open(log, O_WRONLY | O_CREAT | O_APPEND, 0600)) >= 0)
   {
      ssize_t ignored = syscall(SYS_write, fd, line, snprintf(line, sizeof(line), "%d %s %s\n", n, name, path));
      (void)ignored;
      close(fd);
   }
   if (stop && n == atoi(stop))
      kill(getpid(), getenv("CHECK_TERM") ? SIGTERM : SIGKILL);
   /* Stay in this step long enough for the test to ask for another exit. */
   if (log && (stop = getenv("CHECK_PAUSE")) && n == atoi(stop))
   {
      struct timespec left = { 1, 0 };
      snprintf(line, sizeof(line), "%s.paused", log);
      if ((fd = real_open(line, O_WRONLY | O_CREAT, 0600)) >= 0)
         close(fd);
      while (nanosleep(&left, &left) && errno == EINTR) { }
   }
}

static void step_fd(const char *name, int fd)
{
   char proc[48], path[4096];
   ssize_t n;
   snprintf(proc, sizeof(proc), "/proc/self/fd/%d", fd);
   if ((n = readlink(proc, path, sizeof(path) - 1)) <= 0)
      return;
   path[n] = '\0';
   step(name, path);
}

#define NEXT(type, name) static type real; if (!real) real = (type)dlsym(RTLD_NEXT, name)

ssize_t write(int fd, const void *data, size_t size)
{
   typedef ssize_t (*call)(int, const void*, size_t);
   const char *full = getenv("CHECK_FULL");
   NEXT(call, "write");
   step_fd("write", fd);
   if (full)
   {
      /* No room left below this folder. */
      char proc[48], path[4096];
      snprintf(proc, sizeof(proc), "/proc/self/fd/%d", fd);
      ssize_t n = readlink(proc, path, sizeof(path) - 1);
      if (n > 0 && (path[n] = 0, !strncmp(path, full, strlen(full))))
      {
         errno = ENOSPC;
         return -1;
      }
   }
   return real(fd, data, size);
}

/* A frontend for another release. */
FILE *fopen(const char *path, const char *mode)
{
   typedef FILE *(*call)(const char*, const char*);
   const char *other = getenv("CHECK_CMDLINE");
   const char *delay = getenv("CHECK_DELAY");
   NEXT(call, "fopen");
   if (*mode == 'r' && delay &&
         strstr(path, !strcmp(delay, "slot") ? "/Pair.state1" : "/Pair.state.auto"))
   {
      fprintf(stderr, "Delaying state read\n");
      if (getenv("CHECK_COMMANDS"))
      {
         /* Keep the worker late even with a translated armhf startup. */
         for (int i = 0; i < 2000 && !__atomic_load_n(&quitting, __ATOMIC_ACQUIRE); i++)
            usleep(2000);
      }
      else
         usleep(120000);
   }
   if (getenv("CHECK_MEMINFO") && !strcmp(path, "/proc/meminfo"))
      path = getenv("CHECK_MEMINFO");
   return real(other && !strcmp(path, "/proc/cmdline") ? other : path, mode);
}
FILE *fopen64(const char *path, const char *mode) { return fopen(path, mode); }

/* Commands by frame, "20 LOAD_STATE_SLOT 1;40 RESET". */
ssize_t read(int fd, void *data, size_t size)
{
   typedef ssize_t (*call)(int, void*, size_t);
   static const char *next;
   static int frame;
   int length, due;
   NEXT(call, "read");
   if (fd || !getenv("CHECK_COMMANDS"))
      return real(fd, data, size);
   if (!next)
      next = getenv("CHECK_COMMANDS");
   frame++;
   if (sscanf(next, "%d %n", &due, &length) < 1 || frame < due)
      return 0;
   next += length;
   /* After PAUSE_TOGGLE, input polling runs outside the core lock.
    * Holding an ordinary input read inside a frame would block the writer.
    * Give the periodic writer three one-second intervals and cut power
    * without letting either the game or the closing flush run again. */
   if (!strcmp(next, "PAUSE_THEN_CUT"))
   {
      struct timespec left = { 3, 0 };
      while (nanosleep(&left, &left) && errno == EINTR) { }
      kill(getpid(), SIGKILL);
   }
   length = strcspn(next, ";");
   if ((size_t)length + 1 > size)
      return 0;
   memcpy(data, next, length);
   ((char*)data)[length] = '\n';
   if (length == 4 && !memcmp(next, "QUIT", length))
      __atomic_store_n(&quitting, 1, __ATOMIC_RELEASE);
   next += length + (next[length] == ';');
   return length + 1;
}

int fsync(int fd)
{
   typedef int (*call)(int);
   NEXT(call, "fsync");
   step_fd("fsync", fd);
   const char *mode = getenv("CHECK_BATTERY_SYNC");
   if (mode && __atomic_load_n(&syncing_battery, __ATOMIC_RELAXED))
   {
      char proc[48], path[4096];
      snprintf(proc, sizeof(proc), "/proc/self/fd/%d", fd);
      ssize_t n = readlink(proc, path, sizeof(path) - 1);
      if (n > 0)
      {
         path[n] = 0;
         if (!strcmp(path, getenv("CHECK_ROOT")))
         {
            if (!strcmp(mode, "once"))
               __atomic_store_n(&syncing_battery, 0, __ATOMIC_RELAXED);
            fprintf(stderr, "Failing battery directory sync\n");
            errno = EIO;
            return -1;
         }
      }
   }
   return real(fd);
}

int rename(const char *from, const char *to)
{
   typedef int (*call)(const char*, const char*);
   NEXT(call, "rename");
   step("rename", to);
   if (getenv("CHECK_BATTERY_SYNC") && (strstr(to, "/Pair.srm") || strstr(to, "/Pair.state.auto")))
      __atomic_store_n(&syncing_battery, strstr(to, "/Pair.srm") != NULL, __ATOMIC_RELAXED);
   return real(from, to);
}

int linkat(int from_dir, const char *from, int to_dir, const char *to, int flags)
{
   typedef int (*call)(int, const char*, int, const char*, int);
   NEXT(call, "linkat");
   step("linkat", to);
   return real(from_dir, from, to_dir, to, flags);
}

int unlink(const char *path)
{
   typedef int (*call)(const char*);
   NEXT(call, "unlink");
   step("unlink", path);
   return real(path);
}

int unlinkat(int fd, const char *path, int flags)
{
   typedef int (*call)(int, const char*, int);
   NEXT(call, "unlinkat");
   step_fd("unlinkat", fd);
   return real(fd, path, flags);
}

int mkstemp(char *path)
{
   typedef int (*call)(char*);
   NEXT(call, "mkstemp");
   step("create", path);
   return real(path);
}
int mkstemp64(char *path) { return mkstemp(path); }
