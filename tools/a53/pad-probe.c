/* Lab only. Append to a disposable copy of RetroArch's task_autodetect.c.
 * Compare the linked parser and compiled profile after identical reset.
 * Run before main so a mismatch cannot start content or save settings. */
#include <time.h>
#include <stdio.h>

static uint64_t bird_pad_time(void)
{
   struct timespec ts;
   if (clock_gettime(CLOCK_MONOTONIC, &ts))
      exit(2);
   return (uint64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}

static void bird_check_pad(void) __attribute__((constructor));
static void bird_check_pad(void)
{
   static const char order[] = "abbabaab";
   unsigned i, j, valid = 0;
   retro_keybind_set reference;
   input_device_info_t info = {0};
   for (i = 0; i < 6 * (sizeof(order) - 1); i++)
   {
      char arm = order[i % (sizeof(order) - 1)];
      autoconfig_handle_t pad = {0};
      uint64_t start, elapsed;
      pad.dir_autoconfig = "/tmp/joypads";
      pad.device_info.vid = 0x484b;
      pad.device_info.pid = 0x14df;
      strcpy(pad.device_info.name, "H700 Gamepad");
      strcpy(pad.device_info.phys, "rocknix-singleadc-joypad/input0");
      strcpy(pad.device_info.joypad_driver, "udev");
      start = bird_pad_time();
      if (arm == 'a')
      {
         config_file_t *file;
         if (!bird_internal_pad(&pad))
            exit(3);
         file = config_file_new_from_path_to_string("/tmp/joypads/H700 Gamepad.cfg");
         if (!file || input_autoconfigure_get_config_file_affinity(&pad, file) != 50)
            exit(4);
         input_autoconfigure_set_config_file(&pad, file, 0);
         input_config_reset_autoconfig_binds(0);
         input_config_set_autoconfig_binds(0, file);
         config_file_free(file);
      }
      else
      {
         if (!input_autoconfigure_scan_config_files_external(&pad) || pad.autoconfig_file)
            exit(5);
         input_config_reset_autoconfig_binds(0);
         bird_bind_pad(0);
      }
      elapsed = bird_pad_time() - start;
      if (!i)
      {
         memcpy(reference, input_autoconf_binds[0], sizeof(reference));
         info = pad.device_info;
         for (j = 0; j < RARCH_BIND_LIST_END; j++)
            valid += reference[j].valid;
      }
      if (!info.autoconfigured || valid != 33 ||
          strcmp(info.display_name, pad.device_info.display_name) ||
          strcmp(info.config_name, pad.device_info.config_name) ||
          !pad.device_info.autoconfigured)
         exit(6);
      for (j = 0; j < RARCH_BIND_LIST_END; j++)
      {
         struct retro_keybind *bind = &input_autoconf_binds[0][j];
         if (bind->joyaxis != reference[j].joyaxis || bind->joykey != reference[j].joykey ||
             bind->valid != reference[j].valid || bind->joyaxis_label || bind->joykey_label)
         {
            fprintf(stderr, "mismatch at bind %u\n", j);
            exit(7);
         }
         /* A reconnect must clear stale keys, axes and validity. */
         bind->joyaxis = 17;
         bind->joykey = 31;
         bind->valid = true;
      }
      printf("%c %llu %u/%u\n", arm, (unsigned long long)elapsed,
            valid, (unsigned)RARCH_BIND_LIST_END);
   }
   exit(0);
}
