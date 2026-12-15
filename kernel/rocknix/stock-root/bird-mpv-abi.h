/* Linux AArch64 LP64 and mpv 0.38's exported client API. Only the
 * retained provider needs this adapter. The independent MPV uses its
 * own headers, file-local options and playlist directly. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>

#ifdef BIRD_MPV_SDK
#include <libavutil/md5.h>
#include <libmpv/client.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#else
#define BIRD_MPV_ABI
#define AT_FDCWD (-100)
#define AT_SYMLINK_NOFOLLOW 0x100
#define RENAME_NOREPLACE 1
#define O_RDONLY 0
#define O_WRONLY 1
#define O_CREAT 0100
#define O_EXCL 0200
#define O_NONBLOCK 04000
#define O_DIRECTORY 040000
#define O_NOFOLLOW 0100000
#define O_CLOEXEC 02000000
#define S_ISREG(m) (((m) & 0170000) == 0100000)
#define ENOENT 2
#define EEXIST 17
#define errno (*__errno_location())
struct stat {
    uint64_t st_dev, st_ino;
    uint32_t st_mode, st_nlink, uid, gid;
    uint64_t rdev, pad;
    int64_t st_size, blocksize, blocks, atime, atime_nsec, st_mtime, rest[4];
};
int *__errno_location(void);
int stat(const char *, struct stat *);
int fstat(int, struct stat *);
int openat(int, const char *, int, ...);
int mkdirat(int, const char *, unsigned);
int close(int);
long read(int, void *, size_t);
long write(int, const void *, size_t);
int fsync(int);
int unlinkat(int, const char *, int);
int renameat(int, const char *, int, const char *);
int renameat2(int, const char *, int, const char *, unsigned);
int fstatat(int, const char *, struct stat *, int);
int getpid(void);
int snprintf(char *, size_t, const char *, ...);
int strcmp(const char *, const char *);
int strncmp(const char *, const char *, size_t);
char *strrchr(const char *, int);
char *strstr(const char *, const char *);
size_t strlen(const char *);
size_t strcspn(const char *, const char *);
size_t strspn(const char *, const char *);
void *memchr(const void *, int, size_t);
void av_md5_sum(uint8_t *, const uint8_t *, size_t);

typedef struct mpv_handle mpv_handle;
typedef struct { int event_id, error; uint64_t reply_userdata; void *data; } mpv_event;
typedef struct { const char *name; uint64_t id; } mpv_event_hook;
typedef struct {
    int reason, error;
    int64_t playlist_entry_id, playlist_insert_id;
    int playlist_insert_num_entries;
} mpv_event_end_file;

enum { MPV_FORMAT_FLAG = 3, MPV_FORMAT_INT64 = 4, MPV_FORMAT_DOUBLE = 5 };
enum { MPV_EVENT_SHUTDOWN = 1, MPV_EVENT_END_FILE = 7,
       MPV_EVENT_PLAYBACK_RESTART = 21, MPV_EVENT_HOOK = 25 };
enum { MPV_END_FILE_REASON_EOF = 0, MPV_END_FILE_REASON_STOP = 2,
       MPV_END_FILE_REASON_QUIT = 3, MPV_END_FILE_REASON_REDIRECT = 5 };
mpv_event *mpv_wait_event(mpv_handle *, double);
int mpv_hook_add(mpv_handle *, uint64_t, const char *, int);
int mpv_hook_continue(mpv_handle *, uint64_t);
int mpv_get_property(mpv_handle *, const char *, int, void *);
char *mpv_get_property_string(mpv_handle *, const char *);
int mpv_set_property(mpv_handle *, const char *, int, void *);
int mpv_set_property_string(mpv_handle *, const char *, const char *);
void mpv_free(void *);
#endif

_Static_assert(offsetof(struct stat, st_mode) == 16 && offsetof(struct stat, st_nlink) == 20 &&
               offsetof(struct stat, st_size) == 48 && offsetof(struct stat, st_mtime) == 88 &&
               sizeof(struct stat) == 128, "review AArch64 stat layout");
_Static_assert(offsetof(mpv_event, data) == 16 && offsetof(mpv_event_hook, id) == 8 &&
               offsetof(mpv_event_end_file, playlist_insert_num_entries) == 24,
               "review MPV event layout");
