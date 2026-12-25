/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Keep this song (docs/KEEP_SONG.md): the tune of a game as a small file in
 * Listen. Included by save.c after bird-recap.h. check-song.py runs it.
 *
 * A song is the core's state and the address of the game, 3 to 70 KB. The game
 * itself plays it: started from that state without buttons, saves, achievements
 * or moving pictures. So it needs the game, and the core that made it.
 *
 * The first line of the file says what it is. Then, one a line: the game below
 * ROMS, the core, after how many frames it starts again (0: never), and three
 * numbers of the state: its size, packed, and its checksum. zlib data follows. */
#include <sys/file.h>
#ifndef BIRD_SONG_WORD
#define BIRD_SONG_WORD "/storage/bird-data/Bird/state/keep-song"
#endif
#define BIRD_SONG_ROMS   "/storage/roms/"
#ifndef BIRD_SONG_LISTEN
#define BIRD_SONG_LISTEN "/storage/media/LISTEN"
#endif
#define BIRD_SONG_FOLDER BIRD_SONG_LISTEN "/Game songs"
#define BIRD_SONG_KEPT   BIRD_SAVE_RUN "/song-kept"
#define BIRD_SONG_AWAKE  BIRD_SAVE_RUN "/stay-awake"
#define BIRD_SONG_TAG    "BIRDSONG1\n"

enum { BIRD_SONG_MOST = 4 << 20, BIRD_SONG_NAMES = 99 };

/* Systems whose cores are light enough to run for their sound alone and whose
 * saves all go through RetroArch, which a song tells to keep its hands off. */
static const char *const bird_song_folders[] = {
   "GB", "GBC", "GBA", "SGB", "FC", "SNES", "MD", "MS", "GG", "PCE"
};

struct bird_song_note
{
   char game[PATH_MAX_LENGTH];     /* below BIRD_SONG_ROMS */
   char core[64];
   unsigned loop, size, packed, crc;
};

static sthread_t *song_thread;     /* the one that writes a file */

/* ---- In a game ---- */

/* The song's game, core and folder. False where a song can't be kept. */
static bool bird_song_game(struct bird_song_note *note, const char **title)
{
   const char *path = path_get(RARCH_PATH_CONTENT);
   const char *core = path_get(RARCH_PATH_CORE), *slash;
   size_t i, n;
   if (!path || strncmp(path, BIRD_SONG_ROMS, sizeof(BIRD_SONG_ROMS) - 1) || !core)
      return false;
   path += sizeof(BIRD_SONG_ROMS) - 1;
   core  = path_basename(core);
   n     = strcspn(path, "/");
   if (!path[n] || strlen(path) >= sizeof(note->game) || strchr(path, '\n') ||
         !(slash = strstr(core, "_libretro.")) || (size_t)(slash - core) >= sizeof(note->core))
      return false;
   for (i = 0; i < ARRAY_SIZE(bird_song_folders); i++)
      if (strlen(bird_song_folders[i]) == n && !memcmp(path, bird_song_folders[i], n))
         break;
   if (i == ARRAY_SIZE(bird_song_folders))
      return false;
   strcpy(note->game, path);
   snprintf(note->core, sizeof(note->core), "%.*s", (int)(slash - core), core);
   *title = strrchr(path, '/') + 1;
   return true;
}

/* Whether the menu in a game has a row for it. Asked each time it opens. */
bool bird_song_can(void)
{
   struct bird_song_note note;
   const char *title;
   return !bird_song_on() && bird_word_on(BIRD_SONG_WORD) &&
      bird_song_game(&note, &title) && core_info_current_supports_savestate();
}

static bool bird_song_store(const char *path, const struct bird_song_note *note, const void *packed)
{
   char head[PATH_MAX_LENGTH + 160];
   int n = snprintf(head, sizeof(head), BIRD_SONG_TAG "%s\n%s\n%u\n%u %u %u\n", note->game,
         note->core, note->loop, note->size, note->packed, note->crc);
   struct bird_save *save = bird_save_begin(path, false);
   return bird_save_end(save, bird_save_chunk(save, head, n) &&
         bird_save_chunk(save, packed, note->packed), NULL);
}

struct bird_song_job
{
   struct bird_song_note note;
   char name[256];
   uint8_t state[];
};

static void bird_song_write(void *data)
{
   struct bird_song_job *job = (struct bird_song_job*)data;
   char path[sizeof(BIRD_SONG_FOLDER) + sizeof(job->name) + 16];
   uLongf length = compressBound(job->note.size);
   uint8_t *packed = (uint8_t*)malloc(length);
   unsigned i;
   bool ok = false;
   mkdir(BIRD_SONG_LISTEN, 0755);
   mkdir(BIRD_SONG_FOLDER, 0755);
   job->note.crc = (uint32_t)crc32_z(0, job->state, job->note.size);
   if (packed && compress2(packed, &length, job->state, job->note.size, 6) == Z_OK)
      for (i = 1, job->note.packed = length; i <= BIRD_SONG_NAMES; i++)
      {
         snprintf(path, sizeof(path), BIRD_SONG_FOLDER "/%s %u.song", job->name, i);
         if (access(path, F_OK))
         {
            ok = bird_song_store(path, &job->note, packed);
            break;
         }
      }
   free(packed);
   free(job);
   if (ok)
   {
      /* Listen shows it once the game has ended (bird-save-queue.h). */
      int fd = open(BIRD_SONG_KEPT, O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
      if (fd >= 0)
         close(fd);
      RARCH_LOG("[Song] Kept as \"%s\".\n", path);
   }
   else
      RARCH_ERR("[Song] Could not be written.\n");
}

/* Before the process ends, or before a second one. */
void bird_song_wait(void)
{
   if (song_thread)
      sthread_join(song_thread);
   song_thread = NULL;
}

/* Main thread, between two frames. Takes the state, which costs less than a
 * frame, and leaves the card to a thread. False: nothing was kept. */
bool bird_song_keep(void)
{
   retro_ctx_serialize_info_t info;
   struct bird_song_job *job;
   const char *title, *end;
   size_t size = core_serialize_size(), n;
   if (!bird_song_can() || !size || size > BIRD_SONG_MOST ||
         !(job = (struct bird_song_job*)calloc(1, sizeof(*job) + size)))
      return false;
   bird_song_game(&job->note, &title);
   /* "Game (USA) [!].zip" becomes "Game". */
   end = strrchr(title, '.');
   n   = end && end > title ? (size_t)(end - title) : strlen(title);
   for (end = title + 1; end + 1 < title + n; end++)
      if (*end == ' ' && (end[1] == '(' || end[1] == '['))
         n = end - title;
   /* A cut may not leave half a letter behind. */
   if (n > 200)
      for (n = 200; n && ((uint8_t)title[n] & 0xc0) == 0x80; n--);
   memcpy(job->name, title, n);
   job->note.size = size;
   info.data       = job->state;
   info.data_const = NULL;
   info.size       = size;
   if (!core_serialize(&info))
   {
      free(job);
      return false;
   }
   bird_song_wait();
   if (!(song_thread = sthread_create(bird_song_write, job)))
      bird_song_write(job);
   return true;
}

/* ---- Playing one ---- */

static struct
{
   const char *path;
   struct bird_song_note note;
   uint8_t *state, *packed;
   void *frame;
   unsigned at;            /* frames since it began */
   unsigned held;
   bool ready, refused, draw;
} song;

/* The session was started for a song (bird-session.h asks first). */
bool bird_song_on(void)
{
   static int on = -1;
   if (on < 0)
   {
      song.path = getenv("BIRD_SONG");
      on        = song.path && *song.path;
   }
   return on;
}

static bool bird_song_read(void)
{
   char line[PATH_MAX_LENGTH];
   struct bird_song_note *note = &song.note;
   const char *core = path_basename(path_get(RARCH_PATH_CORE));
   uLongf length;
   bool ok;
   FILE *file = fopen(song.path, "re");
   ok = file && fgets(line, sizeof(line), file) && !strcmp(line, BIRD_SONG_TAG) &&
      fgets(note->game, sizeof(note->game), file) && fgets(note->core, sizeof(note->core), file) &&
      fgets(line, sizeof(line), file) && sscanf(line, "%u", &note->loop) == 1 &&
      fgets(line, sizeof(line), file) &&
      sscanf(line, "%u %u %u", &note->size, &note->packed, &note->crc) == 3 &&
      note->size && note->size <= BIRD_SONG_MOST && note->packed && note->packed <= BIRD_SONG_MOST;
   if (ok)
   {
      note->game[strcspn(note->game, "\n")] = 0;
      note->core[strcspn(note->core, "\n")] = 0;
      length = note->size;
      ok = !strncmp(core, note->core, strlen(note->core)) &&
         !strncmp(core + strlen(note->core), "_libretro.", 10) &&
         (song.state = (uint8_t*)malloc(note->size)) && (song.packed = (uint8_t*)malloc(note->packed)) &&
         fread(song.packed, 1, note->packed, file) == note->packed &&
         uncompress(song.state, &length, song.packed, note->packed) == Z_OK &&
         length == note->size && (uint32_t)crc32_z(0, song.state, length) == note->crc;
   }
   if (file)
      fclose(file);
   return ok;
}

static bool bird_song_start(void)
{
   retro_ctx_serialize_info_t info;
   info.data       = NULL;
   info.data_const = song.state;
   info.size       = song.note.size;
   song.at         = 0;
   return core_unserialize(&info);
}

static int16_t bird_song_nobody(unsigned port, unsigned device, unsigned idx, unsigned id)
{
   return 0;
}

/* A closed lid only darkens the screen while this is held (docs/APPS.md). */
static void bird_song_awake(void)
{
   int i, fd = open(BIRD_SONG_AWAKE, O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
   for (i = 0; fd >= 0 && i < 20 && flock(fd, LOCK_EX | LOCK_NB); i++)
      usleep(1000);
}

/* Before each frame of a song. False when the person leaves. The core has
 * drawn two frames first, as for a resume. */
bool bird_song_turn(unsigned buttons, uint64_t frames)
{
   unsigned pressed = buttons & ~song.held;
   if (!song.ready)
   {
      song.held = buttons;
      if (frames < 2)
         return true;
      song.ready = song.draw = true;
      runloop_state_get_ptr()->current_core.retro_set_input_state(bird_song_nobody);
      song.refused = !bird_song_read() || !bird_song_start();
      if (song.refused)
         RARCH_ERR("[Song] \"%s\" can't be played by this core.\n", song.path);
      else
         bird_song_awake();
      return true;
   }
   song.held = buttons;
   if (pressed & (1 << RETRO_DEVICE_ID_JOYPAD_B))
      return false;
   if (song.refused)
      return true;
   song.at++;
   if (pressed & (1 << RETRO_DEVICE_ID_JOYPAD_A))
   {
      /* The tune starts again from here on, or no longer does. */
      song.note.loop = song.note.loop ? 0 : song.at;
      song.draw      = true;
      if (!bird_song_store(song.path, &song.note, song.packed))
         RARCH_ERR("[Song] The new end was not written.\n");
   }
   return !song.note.loop || song.at < song.note.loop || bird_song_start();
}

/* The picture of the moment, still, with a line of help. Nothing is drawn
 * after that. False: leave the screen alone. */
bool bird_song_picture(const void **data, unsigned w, unsigned h, size_t *pitch, unsigned bytes)
{
   unsigned y;
   if (!song.ready)
      return true;
   if (!song.draw || !*data || *data == RETRO_HW_FRAME_BUFFER_VALID)
      return false;
   free(song.frame);
   if (!(song.frame = malloc((size_t)w * h * bytes)))
      return true;
   if (song.refused)
      memset(song.frame, 0, (size_t)w * h * bytes);
   else
      for (y = 0; y < h; y++)
         memcpy((uint8_t*)song.frame + (size_t)y * w * bytes, (const uint8_t*)*data + y * *pitch, w * bytes);
   bird_recap_line(song.frame, w, h, bytes, song.refused ? "TOO OLD.  B: BACK" :
         song.note.loop ? "A: DON'T LOOP  B: BACK" : "A: LOOP HERE  B: BACK");
   *data     = song.frame;
   *pitch    = (size_t)w * bytes;
   song.draw = false;
   return true;
}
