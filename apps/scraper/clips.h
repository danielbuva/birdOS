/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Short game videos the card already has, made into what the menu can show:
 * frames of 4x4 blocks, so the menu decodes no video (docs/SCRAPER.md, Clips).
 * mpv, which birdOS carries for films, takes them apart. Part of
 * bird-scraper.c, which includes it after the pictures a person brought.
 *
 * No server we may use offers videos, so nothing is downloaded: a card scraped
 * by another system, or files put there by hand. About 4 MB a game, and only
 * with Pictures set to Video in the menu. */

#define CLIP_MAGIC "BIRDCLP1"
#if defined(KIT_NARROW) && KIT_NARROW
#define CLIP_WIDTH ((int)ART_NARROW_WIDTH)
#else
#define CLIP_WIDTH 256
#endif
#define CLIP_HEIGHT 192
#define CLIP_FPS 12
#define CLIP_SECONDS 15
#define CLIP_VIDEO_MOST ((off_t)200 << 20)

struct clip_job { int game; char *video; };
static struct clip_job *clip_jobs;
static int clip_count, clip_room, clips_done, clips_failed;
static bool clips_planned;
static pid_t clip_player;               /* under lock */

static void find_videos(struct locals *l, const char *directory)
{
    static const char *const folders[] = { "videos", "media/videos" };
    static const char *const kinds[] = { ".mp4", ".mkv", ".avi", ".webm" };
    char name[1024];
    for (unsigned f = 0; f < sizeof(folders) / sizeof(*folders); f++) {
        snprintf(name, sizeof(name), "%s/%s/%s", roms, directory, folders[f]);
        size_t base = strlen(name);
        DIR *d = opendir(name);
        for (struct dirent *e; d && (e = readdir(d));) {
            const char *dot = strrchr(e->d_name, '.');
            bool video = false;
            for (unsigned k = 0; dot && k < sizeof(kinds) / sizeof(*kinds); k++)
                video = video || !strcasecmp(dot, kinds[k]);
            if (!video || e->d_name[0] == '.')
                continue;
            size_t length = (size_t)(dot - e->d_name);
            if (length > 6 && !strncasecmp(e->d_name + length - 6, "-video", 6))
                length -= 6;
            snprintf(name + base, sizeof(name) - base, "/%s", e->d_name);
            local_add(l, stem_hash(e->d_name, length), name, 0);
        }
        if (d)
            closedir(d);
    }
}

static void clip_path(char *to, size_t size, art_u64 game, const char *end)
{
    snprintf(to, size, "%s/clips/%016llx.clp%s", files, (unsigned long long)game, end);
}

/* Which games have a video that is newer than what was made of it. */
static void plan_clips(void)
{
    for (int s = 0; s < system_count && !stop; s++) {
        struct locals own = { 0 };
        find_videos(&own, systems[s].directory);
        if (own.count)
            qsort(own.item, (size_t)own.count, sizeof(*own.item), local_order);
        for (int g = systems[s].first; own.count && g < systems[s].first + systems[s].count; g++) {
            const char *name = strrchr(games[g].path, '/') + 1, *dot = strrchr(name, '.');
            struct local key = { .stem = stem_hash(name, dot ? (size_t)(dot - name) : strlen(name)) };
            struct local *found = bsearch(&key, own.item, (size_t)own.count, sizeof(key), local_order);
            struct stat video, made_of;
            char out[600];
            if (!found || stat(found->file, &video) || !video.st_size || video.st_size > CLIP_VIDEO_MOST)
                continue;
            clip_path(out, sizeof(out), games[g].hash, "");
            if (!stat(out, &made_of) && made_of.st_mtime >= video.st_mtime)
                continue;
            if (clip_count == clip_room) {
                struct clip_job *more = realloc(clip_jobs, (size_t)(clip_room + 64) * sizeof(*more));
                if (!more)
                    break;
                pthread_mutex_lock(&lock);
                clip_jobs = more, clip_room += 64;
                pthread_mutex_unlock(&lock);
            }
            clip_jobs[clip_count] = (struct clip_job){ g, strdup(found->file) };
            pthread_mutex_lock(&lock);
            clip_count++;
            pthread_mutex_unlock(&lock);
        }
        for (int i = 0; i < own.count; i++)
            free(own.item[i].file);
        free(own.item);
    }
}

/* The frames as PNG files in `folder`, in memory. */
static bool take_apart(const char *video, const char *folder)
{
    const char *player = env("BIRD_PLAYER", "/usr/bin/mpv");
    char to[700], filter[200], length[32];
    int status = 0;
    pid_t pid;
    snprintf(to, sizeof(to), "--vo-image-outdir=%s", folder);
    snprintf(filter, sizeof(filter), "--vf=lavfi=[fps=%d,scale=%d:%d:force_original_aspect_ratio=decrease:"
             "force_divisible_by=4]", CLIP_FPS, CLIP_WIDTH, CLIP_HEIGHT);
    snprintf(length, sizeof(length), "--length=%d", CLIP_SECONDS);
    char *arguments[] = { (char *)"mpv", (char *)"--no-config", (char *)"--no-terminal", (char *)"--no-audio",
                          length, filter, (char *)"--vo=image", (char *)"--vo-image-format=png", to,
                          (char *)"--", (char *)video, NULL };
    pthread_mutex_lock(&lock);
    bool started = !stop && !posix_spawn(&pid, player, NULL, NULL, arguments, environ);
    clip_player = started ? pid : 0;
    pthread_mutex_unlock(&lock);
    if (!started)
        return false;
    /* Without reaping, so that the screen can still end it by its number. */
    siginfo_t ended;
    while (waitid(P_PID, (id_t)pid, &ended, WEXITED | WNOWAIT) && errno == EINTR)
        ;
    pthread_mutex_lock(&lock);
    clip_player = 0;
    pthread_mutex_unlock(&lock);
    while (waitpid(pid, &status, 0) < 0 && errno == EINTR)
        ;
    return WIFEXITED(status) && !WEXITSTATUS(status);
}

/* One frame: its size is the first one's, or the clip is refused. */
static bool add_frame(FILE *out, const char *png, unsigned *width, unsigned *height)
{
    png_image image = { .version = PNG_IMAGE_VERSION };
    uint8_t *pixels = NULL;
    bool good = false;
    if (!png_image_begin_read_from_file(&image, png))
        return false;
    image.format = PNG_FORMAT_RGB;
    if (!*width)
        *width = image.width, *height = image.height;
    if (image.width != *width || image.height != *height || !image.width || image.width > ART_WIDTH ||
        !image.height || image.height > ART_HEIGHT || image.width % 4 || image.height % 4 ||
        !(pixels = malloc(PNG_IMAGE_SIZE(image))) || !png_image_finish_read(&image, NULL, pixels, 0, NULL))
        goto out;
    good = true;
    for (unsigned y = 0; y < image.height && good; y += 4)
        for (unsigned x = 0; x < image.width && good; x += 4) {
            uint8_t block[16][3], packed[8];
            for (int i = 0; i < 16; i++)
                memcpy(block[i], pixels + 3 * ((y + (unsigned)i / 4) * image.width + x + (unsigned)i % 4), 3);
            block_encode((const uint8_t (*)[3])block, packed);
            good = fwrite(packed, sizeof(packed), 1, out) == 1;
        }
out:
    free(pixels);
    png_image_free(&image);
    return good;
}

/* Written beside its name and moved there whole. */
static bool make_clip(const struct clip_job *job)
{
    char folder[] = "/tmp/bird-clip-XXXXXX", frame[600], out[600], part[600];
    uint8_t head[ART_UNIT] = CLIP_MAGIC;
    unsigned width = 0, height = 0, frames = 0;
    bool good = false;
    FILE *file = NULL;
    if (!mkdtemp(folder))
        return false;
    bool decoded = take_apart(job->video, folder);
    clip_path(out, sizeof(out), games[job->game].hash, "");
    clip_path(part, sizeof(part), games[job->game].hash, ".new");
    if (decoded && (file = fopen(part, "wbe")))
        good = fwrite(head, sizeof(head), 1, file) == 1;
    /* mpv numbers its files from 1. Each is removed once read, or unread. */
    for (unsigned n = 1; n <= CLIP_FPS * CLIP_SECONDS + CLIP_FPS; n++) {
        snprintf(frame, sizeof(frame), "%s/%08u.png", folder, n);
        if (access(frame, F_OK))
            break;
        if (good && !stop && (good = add_frame(file, frame, &width, &height)))
            frames++;
        unlink(frame);
    }
    rmdir(folder);
    good = good && !stop && frames >= 2;
    if (good) {
        uint16_t numbers[4] = { (uint16_t)width, (uint16_t)height, CLIP_FPS, (uint16_t)frames };
        memcpy(head + 8, numbers, sizeof(numbers));
        good = !fseek(file, 0, SEEK_SET) && fwrite(head, sizeof(head), 1, file) == 1 && !fflush(file) &&
               !fsync(fileno(file));
    }
    if (file && fclose(file))
        good = false;
    if (good)
        good = !rename(part, out);
    if (!good)
        unlink(part);
    return good;
}

/* Only with PICTURES: VIDEO in the menu: they cost time and card space. */
static bool clips_chosen(void)
{
    char name[600], word[5] = { 0 };
    snprintf(name, sizeof(name), "%s/pictures", state);
    int fd = open(name, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    struct stat st;
    bool on = fd >= 0 && !fstat(fd, &st) && S_ISREG(st.st_mode) &&
              read(fd, word, sizeof(word)) == sizeof(word) && !memcmp(word, "video", 5);
    if (fd >= 0)
        close(fd);
    return on;
}

static void *clipper(void *unused)
{
    char folder[600];
    (void)unused;
    if (clips_chosen() && !access(env("BIRD_PLAYER", "/usr/bin/mpv"), X_OK))
        plan_clips();
    snprintf(folder, sizeof(folder), "%s/clips", files);
    if (clip_count)
        mkdir(folder, 0755);
    pthread_mutex_lock(&lock);
    clips_planned = true;
    pthread_mutex_unlock(&lock);
    tell_screen();
    for (int i = 0; i < clip_count && !stop; i++) {
        bool good = make_clip(&clip_jobs[i]);
        pthread_mutex_lock(&lock);
        clips_done++;
        clips_failed += !good;
        pthread_mutex_unlock(&lock);
        tell_screen();
    }
    for (int i = 0; i < clip_count; i++)
        free(clip_jobs[i].video);
    free(clip_jobs);
    return NULL;
}

/* B leaves now: a video being taken apart is made next time. */
static void stop_clip_player(void)
{
    pthread_mutex_lock(&lock);
    if (clip_player)
        kill(clip_player, SIGKILL);
    pthread_mutex_unlock(&lock);
}
