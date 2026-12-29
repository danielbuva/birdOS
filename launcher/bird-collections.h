/* Collections, the "Add to" page and the random game (docs/COLLECTIONS.md).
 *
 * A collection is Bird/state/collections/NAME.txt with one address a line, as
 * in favorites.txt. Nothing is kept between presses but the names and the rows
 * of the open one; adding and removing rewrite the file from its own lines, so
 * a line this card can't resolve is never lost. Nothing here runs before the
 * first picture unless that picture is a collection page.
 *
 * Included by bird-launcher.c, behind the items and the settings. */
#ifndef BIRD_COLLECTIONS_H
#define BIRD_COLLECTIONS_H

#define COLLECTION_SUFFIX ".txt"
/* Room for the folder of whoever plays (bird-person.h) and a name in it. */
#define COLLECTION_PATH_BYTES (sizeof(COLLECTIONS_PATH) + PERSON_MAX + COLLECTION_NAME_MAX + 32U)

/* "Finished" is a collection like any other that every game's "Add to" page
 * offers, and whose games carry a tick in the lists. The file is named in
 * English in every language; the menu shows the word in its own. */
#define FINISHED_NAME "Finished"
/* The one that stands for all of Read or Watch (bird-shelf.h). */
#define ALL_NAME "All"

/* exFAT does not tell capitals apart, and neither does this. */
static __attribute__((noinline, minsize)) int is_collection_name(const char *name, const char *word) {
    while (*word && (*name | 32) == (*word | 32)) name++, word++;
    return !*word && !*name;
}

static int is_finished_name(const char *name) { return is_collection_name(name, FINISHED_NAME); }

static const char *collections_folder(void) {
    return person_path(COLLECTIONS_PATH);
}

static long sys_getdents64(int fd, void *buffer, u64 length) {
    return syscall6(61, fd, (long)buffer, (long)length, 0, 0, 0);
}

static __attribute__((noinline, minsize)) void collection_path(
    const char *name, const char *suffix, char *path) {
    u32 length = append_text(path, 0U, collections_folder());
    length = append_text(path, length, "/");
    length = append_text(path, length, name);
    (void)append_text(path, length, suffix);
}

static int name_before(const char *a, const char *b) {
    while (*a && *a == *b) a++, b++;
    return (u8)*a < (u8)*b;
}

/* A name too long, or not ending in .txt, is no collection. */
static __attribute__((noinline, minsize)) void add_collection_name(const char *file) {
    char name[COLLECTION_NAME_MAX + 1U], label[COLLECTION_NAME_MAX + 1U];
    u32 length = (u32)string_length(file), at;
    if (file[0] == '.' || length <= 4U || length - 4U > COLLECTION_NAME_MAX ||
        !line_is(file + length - 4U, 4U, COLLECTION_SUFFIX) ||
        collection_count == COLLECTION_MAX)
        return;
    length -= 4U;
    for (u32 i = 0U; i < length; i++) {
        u8 byte = (u8)file[i];
        if (byte < 32U) return;
        name[i] = (char)byte;
        label[i] = byte >= 'a' && byte <= 'z' ? (char)(byte - 32U)
                   : byte > 126U ? '?' : (char)byte;
    }
    name[length] = label[length] = 0;
    if (is_finished_name(name))
        (void)append_text(label, 0U, menu_word[WORD_FINISHED]);
    if (is_collection_name(name, ALL_NAME))
        (void)append_text(label, 0U, menu_word[WORD_ALL]);
    for (at = collection_count; at && name_before(label, collection_label[at - 1U]); at--) {
        (void)append_text(collection_file[at], 0U, collection_file[at - 1U]);
        (void)append_text(collection_label[at], 0U, collection_label[at - 1U]);
    }
    (void)append_text(collection_file[at], 0U, name);
    (void)append_text(collection_label[at], 0U, label);
    collection_count++;
}

static __attribute__((noinline, minsize)) void read_collections(void) {
    u64 buffer[128];
    long count;
    int fd = (int)fixed_open(collections_folder(), O_RDONLY | O_CLOEXEC);
    collection_count = 0U;
    if (fd < 0) {
        collections_read = fd == -ENOENT;
        return;
    }
    while ((count = sys_getdents64(fd, buffer, sizeof(buffer))) > 0)
        for (long at = 0; at < count;) {
            /* struct linux_dirent64: the length at 16, the name at 19. */
            const u8 *entry = (const u8 *)buffer + at;
            add_collection_name((const char *)entry + 19);
            at += (long)(entry[16] | (u32)entry[17] << 8);
        }
    collections_read = count == 0;
    sys_close(fd);
}

static u32 collection_rows(void) {
    if (!collections_read && storage_ready) read_collections();
    return collection_count;
}

/* The number of the collection with this file name, or collection_count. */
static __attribute__((noinline, minsize)) u32 find_collection(const char *name) {
    u32 i = 0U;
    while (i < collection_count && !string_equal(name, collection_file[i])) i++;
    return i;
}

/* A reader can return 1 when it has its answer. An edit must copy the
 * entire file, including lines beyond the menu's display limit. A line longer
 * than any address goes to `copy` as it is, in pieces, and into *copied (-1, 0:
 * passed over). */
static __attribute__((noinline, minsize)) long copy_addresses(
    const char *path, int (*line_of)(char *, u32, void *), void *context,
    int copy, u32 *copied) {
    char chunk[512], line[CATALOG_PATH_MAX_BYTES + 2U];
    u32 length = 0U, all = 0U;
    int overflow = 0;
    long fd = fixed_open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return fd;
    for (;;) {
        long n = sys_read((int)fd, chunk, sizeof(chunk));
        if (n == -EINTR) continue;
        if (n < 0 || (all += (u32)n) > LIST_MOST) goto fail;
        for (long i = 0; i < (n ? n : 1); i++) {
            char c = n ? chunk[i] : '\n';
            if (c != '\n') {
                if (length > CATALOG_PATH_MAX_BYTES) {
                    if (copy >= 0 && write_exact(copy, line, length) < 0) goto fail;
                    length = 0U;
                    overflow = 1;
                }
                line[length++] = c;
                continue;
            }
            if (length && line[length - 1U] == '\r') length--;
            if (overflow || length > CATALOG_PATH_MAX_BYTES) {
                line[length] = '\n';
                if (copy >= 0 && write_exact(copy, line, length + 1U) < 0) goto fail;
                if (copied) ++*copied;
            } else if (length) {
                int result = line_of(line, length, context);
                if (result < 0) goto fail;
                if (result > 0) goto done;
            }
            length = 0U;
            overflow = 0;
        }
        if (!n) break;
    }
done:
    sys_close((int)fd);
    return 0;
fail:
    sys_close((int)fd);
    return -1;
}

static long walk_addresses(const char *path, int (*line_of)(char *, u32, void *), void *context) {
    return copy_addresses(path, line_of, context, -1, 0);
}

static u32 section_node(u32 section); /* bird-shelf.h */
static void open_everything(u32 section);

static int take_open_line(char *line, u32 length, void *context) {
    u32 item;
    (void)context;
    if (!item_line_well_formed(line, length)) return 0;
    item = find_item(line, length);
    if (item == ITEM_NONE ||
        (item >= ITEM_NODE && item < ITEM_SYSTEM &&
         node_is_hidden(item & ITEM_INDEX)))
        return 0;
    for (u32 i = 0U; i < open_count; i++)
        if (open_items[i] == item) return 0;
    if (open_section) {
        if (item == (ITEM_NODE | section_node(open_section))) {
            open_everything(open_section);
            return 1;
        }
        if (item < ITEM_MEDIA || item >= ITEM_NODE ||
            catalog_media_category_section(catalog_media_entry_category(item & ITEM_INDEX)) !=
                open_section)
            return 0;
    }
    open_items[open_count++] = item;
    return open_count == COLLECTION_ROWS_MAX;
}

/* Reads the rows of the open collection. 0 if it has none. */
static __attribute__((noinline, minsize)) u32 load_open_collection(void) {
    char path[COLLECTION_PATH_BYTES];
    open_count = open_by_name = 0U;
    collection_path(open_name, COLLECTION_SUFFIX, path);
    if (walk_addresses(path, take_open_line, 0) < 0) open_count = 0U;
    return open_count;
}

struct address_edit {
    const char *address;
    int out;     /* -1: only look */
    int found;
    u32 kept;
};

static int edit_line(char *line, u32 length, void *context) {
    struct address_edit *edit = context;
    if (line_is(line, length, edit->address)) {
        edit->found = 1;
        return edit->out < 0;
    }
    edit->kept++;
    if (edit->out < 0) return 0;
    line[length] = '\n';
    return write_exact(edit->out, line, length + 1U);
}

/* Puts the address at the end of a collection, or takes it out. Its own lines
 * are copied into a new file that replaces it. The last one out takes the
 * collection with it. */
static __attribute__((noinline, minsize)) int write_collection(
    const char *name, const char *address, int add) {
    char path[COLLECTION_PATH_BYTES];
    char temp[COLLECTION_PATH_BYTES];
    struct address_edit edit = {address, -1, 0, 0U};
    long dir, walked;
    int failed;
    collection_path(name, COLLECTION_SUFFIX, path);
    collection_path(name, ".tmp", temp);
    /* "Finished" may be the first there is (mkdirat). */
    if (add) (void)syscall6(34, AT_FDCWD, (long)collections_folder(), 0700, 0, 0, 0);
    edit.out = (int)fixed_create(temp, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (edit.out < 0) return -1;
    walked = copy_addresses(path, edit_line, &edit, edit.out, &edit.kept);
    failed = walked < 0 && walked != -ENOENT;
    if (add && !failed) {
        u32 length = (u32)string_length(address);
        failed = write_exact(edit.out, address, length) < 0 ||
                 write_exact(edit.out, "\n", 1U) < 0;
    }
    failed = failed || sys_fsync(edit.out) < 0;
    failed = sys_close(edit.out) < 0 || failed;
    if (!failed && !add && !edit.kept) {
        failed = fixed_unlink(path) < 0;
        fixed_unlink(temp);
    } else if (!failed) {
        failed = fixed_rename(temp, path) < 0;
    }
    if (failed) {
        fixed_unlink(temp);
        return -1;
    }
    dir = fixed_open(collections_folder(), O_RDONLY | O_CLOEXEC);
    if (dir >= 0) {
        (void)sys_fsync((int)dir);
        sys_close((int)dir);
    }
    return 0;
}

struct address_move {
    const char *address, *before; /* before 0: to the end */
    int out, done;
};

static int move_line(char *line, u32 length, void *context) {
    struct address_move *move = context;
    if (line_is(line, length, move->address)) return 0;
    if (move->before && !move->done && line_is(line, length, move->before)) {
        move->done = 1;
        if (write_exact(move->out, move->address, (u32)string_length(move->address)) < 0 ||
            write_exact(move->out, "\n", 1U) < 0)
            return -1;
    }
    line[length] = '\n';
    return write_exact(move->out, line, length + 1U);
}

/* Moves one line of a collection before another. Lines the card can't show
 * stay where they are. 0: written. */
static __attribute__((noinline, minsize)) int move_in_collection(
    const char *name, const char *address, const char *before) {
    char path[COLLECTION_PATH_BYTES];
    char temp[COLLECTION_PATH_BYTES];
    struct address_move move = {address, before, -1, 0};
    long dir;
    int failed;
    collection_path(name, COLLECTION_SUFFIX, path);
    collection_path(name, ".tmp", temp);
    move.out = (int)fixed_create(temp, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (move.out < 0) return 1;
    failed = copy_addresses(path, move_line, &move, move.out, 0) < 0;
    if (!failed && !move.done)
        failed = write_exact(move.out, address, (u32)string_length(address)) < 0 ||
                 write_exact(move.out, "\n", 1U) < 0;
    failed = failed || sys_fsync(move.out) < 0;
    failed = sys_close(move.out) < 0 || failed;
    failed = failed || fixed_rename(temp, path) < 0;
    if (failed) {
        fixed_unlink(temp);
        return 1;
    }
    dir = fixed_open(collections_folder(), O_RDONLY | O_CLOEXEC);
    if (dir >= 0) {
        (void)sys_fsync((int)dir);
        sys_close((int)dir);
    }
    return 0;
}

static __attribute__((noinline, minsize)) int collection_holds(
    const char *name, const char *address) {
    char path[COLLECTION_PATH_BYTES];
    struct address_edit edit = {address, -1, 0, 0U};
    collection_path(name, COLLECTION_SUFFIX, path);
    (void)walk_addresses(path, edit_line, &edit);
    return edit.found;
}

/* The games ticked, read while the menu waits for a press: drawing a list
 * never reads the card. */
static u32 finished_items[COLLECTION_ROWS_MAX], finished_count;
static int finished_read;

static int take_finished_line(char *line, u32 length, void *context) {
    u32 item;
    (void)context;
    if (!item_line_well_formed(line, length)) return 0;
    item = find_item(line, length);
    if (item < ITEM_MEDIA) finished_items[finished_count++] = item;
    return finished_count == COLLECTION_ROWS_MAX;
}

static __attribute__((noinline, minsize)) void read_finished(void) {
    char path[COLLECTION_PATH_BYTES];
    if (finished_read || !storage_ready) return;
    finished_count = 0U;
    collection_path(FINISHED_NAME, COLLECTION_SUFFIX, path);
    (void)walk_addresses(path, take_finished_line, 0);
    finished_read = 1;
}

static __attribute__((noinline, minsize)) int is_finished(u32 item) {
    if (!finished_read) return 0;
    for (u32 i = 0U; i < finished_count; i++)
        if (finished_items[i] == item) return 1;
    return 0;
}

/* The tick follows the press, before the card is written. */
static __attribute__((noinline, minsize)) void set_finished(u32 item, int add) {
    u32 kept = 0U;
    read_finished(); /* the rest first */
    for (u32 i = 0U; i < finished_count; i++)
        if (finished_items[i] != item) finished_items[kept++] = finished_items[i];
    finished_count = kept;
    if (add && kept < COLLECTION_ROWS_MAX) finished_items[finished_count++] = item;
}

/* On a game's "Add to" page Finished stands first among the collections, and on a
 * book's or a film's All, there before anyone has made them. */
static __attribute__((noinline, minsize)) void offer_collection(const char *offered, u32 word) {
    u32 at = 0U;
    while (at < collection_count && !is_collection_name(collection_file[at], offered)) at++;
    if (at == COLLECTION_MAX) return;
    char name[COLLECTION_NAME_MAX + 1U];
    (void)append_text(name, 0U, at < collection_count ? collection_file[at]
                                                      : offered);
    if (at == collection_count) collection_count++;
    for (; at; at--) {
        (void)append_text(collection_file[at], 0U, collection_file[at - 1U]);
        (void)append_text(collection_label[at], 0U, collection_label[at - 1U]);
    }
    (void)append_text(collection_file[0], 0U, name);
    (void)append_text(collection_label[0], 0U, menu_word[word]);
    /* The list on the card is as it was: read it again next time. */
    collections_read = 0;
    shelf_known = 0U;
}

/* What the keyboard screen is asked to do, in the launch request: "new" and an
 * address, or "edit" and a name. */
static __attribute__((noinline, minsize)) int write_collection_request(
    const char *verb, const char *value) {
    int fd = (int)fixed_create(LAUNCH_REQUEST, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    int failed;
    if (fd < 0) return -1;
    failed = write_exact(fd, verb, string_length(verb)) < 0 ||
             write_exact(fd, value, string_length(value)) < 0 ||
             write_exact(fd, "\n", 1U) < 0;
    if (sys_close(fd) < 0 || failed) {
        fixed_unlink(LAUNCH_REQUEST);
        return -1;
    }
    return 0;
}

/* A song started from a collection goes on through the songs after it, and
 * around to the ones before. The player reads this once and removes it. */
static __attribute__((noinline, minsize)) void write_playlist(u32 first_row) {
    u32 songs = 0U;
    int fd;
    for (u32 i = 0U; i < open_count; i++)
        songs += open_items[i] >= ITEM_MEDIA && open_items[i] < ITEM_NODE;
    if (songs < 2U) return;
    fd = (int)fixed_create(PLAYLIST_PATH, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0) return;
    for (u32 i = 0U; i < open_count; i++) {
        u32 item = open_items[(first_row + i) % open_count];
        const char *path;
        if (item < ITEM_MEDIA || item >= ITEM_NODE) continue;
        path = resolve_live_path(catalog_media_entry_path(item & ITEM_INDEX));
        if (!path) continue;
        if (write_exact(fd, path, string_length(path)) < 0 ||
            write_exact(fd, "\n", 1U) < 0) {
            fixed_unlink(PLAYLIST_PATH);
            break;
        }
    }
    sys_close(fd);
}

#endif
