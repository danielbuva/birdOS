/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <assert.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define RARCH_LOG(...) ((void)0)
enum { OK, THREAD_FAIL, DEVICE_FAIL, OPEN_FAIL, MASTER_FAIL, AUDIO_FAIL, AUDIO_PARTIAL };
static int fault;
static int created, destroyed, opened, closed;

struct gbm_device { int fd; };
typedef struct { struct gbm_device *gbm_dev; int fd; } gfx_ctx_drm_data_t;
typedef struct { int member; } pipewire_core_t;
static int create(pthread_t *t, const pthread_attr_t *att, void *(*f)(void *), void *arg)
{
   if (fault == THREAD_FAIL)
      return 1;
   return pthread_create(t, att, f, arg);
}
#define pthread_create create
static int test_open(const char *name, int flags)
{
   assert(!strcmp(name, "/dev/dri/card1"));
   assert((flags & O_ACCMODE) == O_RDWR);
   if (fault == OPEN_FAIL)
      return -1;
   opened++;
   return 42;
}
#define open test_open
static int test_close(int fd)
{
   assert(fd == 42 && closed < opened);
   closed++;
   return 0;
}
#define close test_close
static void drmDropMaster(int fd) { assert(fd == 42); }
static int drmSetMaster(int fd) { assert(fd == 42); return fault == MASTER_FAIL; }
static struct gbm_device *gbm_create_device(int fd)
{
   if (fault == DEVICE_FAIL)
      return NULL;
   struct gbm_device *device = calloc(1, sizeof(*device));
   assert(device);
   device->fd = fd;
   created++;
   return device;
}
static void gbm_device_destroy(struct gbm_device *device)
{
   assert(device && device->fd == 42);
   destroyed++;
   free(device);
}
static bool bird_pwire_prepare(pipewire_core_t **out, const char *name)
{
   assert(!strcmp(name, "audio_driver"));
   if (fault == AUDIO_FAIL)
      return false;
   *out = calloc(1, sizeof(**out));
   assert(*out);
   ++created;
   return fault != AUDIO_PARTIAL;
}
static void pipewire_core_deinit(pipewire_core_t *pw)
{
   assert(pw);
   free(pw);
   ++destroyed;
}

#include "workers.inc"

int main(void)
{
   for (int pass = 0; pass < 3; ++pass)
      for (fault = OK; fault <= AUDIO_PARTIAL; ++fault)
      {
         opened = created = closed = destroyed = 0;
         gfx_ctx_drm_data_t d = { NULL, -1 };
         bird_begin_graphics();
         assert(!bird_take_gbm(&d, "/dev/dri/card0"));
         if (pass != 0)
         {
            bool present = bird_take_gbm(&d, "/dev/dri/card1");
            bool wanted = fault == OK || fault >= AUDIO_FAIL;
            assert(present == wanted);
            if (present)
            {
               assert(d.gbm_dev && d.fd == 42);
               assert(!bird_take_gbm(&d, "/dev/dri/card1"));
               gbm_device_destroy(d.gbm_dev);
               close(d.fd);
            }
            else
               assert(!d.gbm_dev && d.fd == -1);
         }
         bird_end_graphics();
         bird_end_graphics();
         assert(opened == closed && created == destroyed);
         bird_begin_sound();
         if (pass != 0)
         {
            pipewire_core_t *pw = bird_take_sound();
            bool wanted = fault != THREAD_FAIL && fault < AUDIO_FAIL;
            assert((pw != NULL) == wanted);
            assert(!bird_take_sound());
            if (pw)
               pipewire_core_deinit(pw);
         }
         bird_end_sound();
         bird_end_sound();
         assert(opened == closed && created == destroyed);
      }
   puts("thread, device, ownership, abandoned client and memory recovery passed");
   return 0;
}
