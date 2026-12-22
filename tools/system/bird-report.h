/* Tools > Problem report: what leaves the console in a tester's report, and
 * what never does (docs/CRASH_LOG.md#problem-report).
 *
 * A report is meant to be posted in public, so every line of log text that
 * goes into it passes bird_redact() first. It removes, on one line at a time:
 *
 *   - everything after the first folder of the user's own content: games,
 *     media, saves, states, screenshots, ports. "/storage/roms/gba/My Game.gba"
 *     becomes "/storage/roms/gba/<private>.gba". The ROMS system folder and
 *     the extension (up to eight letters) stay, because they say which emulator and format;
 *   - the value after a word that names a network, a secret or an identity:
 *     SSID, PSK, password, passphrase, secret, token, host, user and nick
 *     names to the end of the line, and serial numbers and UUIDs as one word;
 *   - hardware addresses (Wi-Fi, Bluetooth, BlueZ dev_XX_XX paths) and IP
 *     addresses.
 *
 * Over-redaction is the safe direction: a masked kernel word costs a little
 * detail, a missed name can't be taken back. Lines longer than
 * BIRD_REPORT_LINE are dropped whole, so no path is ever split across two
 * pieces where its second half would no longer look like a path.
 *
 * Only plain C and <string.h>, so the host test compiles it on its own. */
#ifndef BIRD_REPORT_H
#define BIRD_REPORT_H
#include <stddef.h>
#include <string.h>

#define BIRD_REPORT_LINE 2048
/* Room for the worst case: a short path becomes "<private>" plus its folder. */
#define BIRD_REPORT_OUT (3 * BIRD_REPORT_LINE + 64)
#define BIRD_PRIVATE "<private>"

static int bird_lower(int c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }
static int bird_alpha(int c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); }
static int bird_digit(int c) { return c >= '0' && c <= '9'; }
static int bird_alnum(int c) { return bird_alpha(c) || bird_digit(c); }
static int bird_hex(int c)
{
    return bird_digit(c) || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
}

static size_t bird_put(char *out, size_t size, size_t n, const char *s, size_t len)
{
    while (len-- && n + 1 < size)
        out[n++] = *s++;
    return n;
}

/* Folders that hold the user's own things. Each must be a whole path
 * component followed by '/'. The first three also count at the start of a
 * relative path ("ROMS/gba/..."), the rest only inside a path, so "read/write"
 * in a kernel message stays readable. */
static const char *const bird_private_dirs[] = {
    "roms", "saves", "states",
    "savestates", "screenshots", "ports", "media", "listen", "read", "watch",
    "music", "books", "videos", "movies", "downloads", "playlists", "remappings",
    "cheats", "savedata", "home", "root",
};
#define BIRD_RELATIVE_DIRS 3

static int bird_ends_path(const char *s)
{
    if (!*s || *s == '\n' || *s == '\r' || *s == '\t' || *s == '"' || *s == '\'' ||
        *s == '`')
        return 1;
    /* "path=/roms/a b.gba core=mgba": a space before key= ends the path. */
    if (*s != ' ' || !(bird_alpha(s[1]) || s[1] == '_'))
        return 0;
    for (s++; bird_alnum(*s) || *s == '_' || *s == '.' || *s == '-'; s++)
        ;
    return *s == '=';
}

/* The private folder that starts at in + i, as its length, or 0. */
static size_t bird_private_dir(const char *in, size_t i)
{
    int inside = i && in[i - 1] == '/';
    int start = !i || strchr(" \t=\"'`:([,<", in[i - 1]);
    if (!inside && !start)
        return 0;
    size_t len = 0;
    while (in[i + len] && in[i + len] != '/' && !bird_ends_path(in + i + len) &&
           in[i + len] != ' ')
        len++;
    if (!len || in[i + len] != '/' || bird_ends_path(in + i + len + 1) ||
        in[i + len + 1] == ' ')
        return 0;
    for (size_t d = 0; d < sizeof bird_private_dirs / sizeof *bird_private_dirs; d++) {
        const char *name = bird_private_dirs[d];
        if (strlen(name) != len || (!inside && d >= BIRD_RELATIVE_DIRS))
            continue;
        size_t k = 0;
        while (k < len && bird_lower((unsigned char)in[i + k]) == name[k])
            k++;
        if (k == len)
            return len;
    }
    return 0;
}

/* Words whose value is private. Free text runs to the end of the line, an
 * identifier is one word. The word may carry more letters ("SerialNumber",
 * "essid", "wifi.ssid") and must then meet '=', ':' or a quote. */
static const struct { const char *word; int to_end; } bird_private_words[] = {
    {"ssid", 1}, {"psk", 1}, {"passphrase", 1}, {"password", 1}, {"passwd", 1},
    {"secret", 1}, {"token", 1}, {"hostname", 1}, {"username", 1}, {"nickname", 1},
    {"wifi.key", 1}, {"serial", 0}, {"uuid", 0},
};

/* Bytes of in + i that the private word there covers, its value excluded;
 * *to_end says how far the value runs. 0 when there is none. */
static size_t bird_private_word(const char *in, size_t i, int *to_end)
{
    for (size_t w = 0; w < sizeof bird_private_words / sizeof *bird_private_words; w++) {
        const char *word = bird_private_words[w].word;
        size_t k = 0;
        while (word[k] && bird_lower((unsigned char)in[i + k]) == word[k])
            k++;
        if (word[k])
            continue;
        while (bird_alpha(in[i + k]) || in[i + k] == '_' || in[i + k] == '#' ||
               in[i + k] == '.' || in[i + k] == '-')
            k++;
        while (in[i + k] == ' ')
            k++;
        if (in[i + k] == '=' || in[i + k] == ':')
            k++;
        else if (in[i + k] != '"' && in[i + k] != '\'')
            continue;
        while (in[i + k] == ' ' || in[i + k] == '"' || in[i + k] == '\'')
            k++;
        if (!in[i + k] || in[i + k] == '\n')
            continue;
        *to_end = bird_private_words[w].to_end;
        return k;
    }
    return 0;
}

/* XX:XX:XX:XX:XX:XX with ':', '-' or '_' (BlueZ object paths). */
static int bird_mac(const char *in, size_t i)
{
    if (i && (bird_hex(in[i - 1]) || in[i - 1] == ':' || in[i - 1] == '-'))
        return 0;
    if (!bird_hex(in[i]) || !bird_hex(in[i + 1]))
        return 0;
    char sep = in[i + 2];
    if (sep != ':' && sep != '-' && sep != '_')
        return 0;
    for (int k = 0; k < 17; k++)
        if (k % 3 == 2 ? in[i + k] != sep : !bird_hex(in[i + k]))
            return 0;
    return !bird_alnum(in[i + 17]) && in[i + 17] != sep;
}

/* An IPv6 address: hex and colons with "::" or seven colons. Its length. */
static size_t bird_ipv6(const char *in, size_t i)
{
    if (i && (bird_alnum(in[i - 1]) || in[i - 1] == ':'))
        return 0;
    size_t n = 0, colons = 0;
    int pair = 0;
    while (bird_hex(in[i + n]) || in[i + n] == ':') {
        if (in[i + n] == ':') {
            colons++;
            pair |= in[i + n + 1] == ':';
        }
        n++;
    }
    if (bird_alnum(in[i + n]) || colons < 2 || !(pair || colons >= 7))
        return 0;
    return n;
}

/* A dotted IPv4 address. Its length. */
static size_t bird_ipv4(const char *in, size_t i)
{
    if (i && (bird_alnum(in[i - 1]) || in[i - 1] == '.'))
        return 0;
    size_t n = 0;
    for (int part = 0; part < 4; part++) {
        size_t digits = 0;
        while (bird_digit(in[i + n]) && digits < 4) {
            n++;
            digits++;
        }
        if (!digits || digits > 3)
            return 0;
        if (part < 3) {
            if (in[i + n] != '.')
                return 0;
            n++;
        }
    }
    return bird_alnum(in[i + n]) || in[i + n] == '.' ? 0 : n;
}

/* Copy one line from in to out with everything private removed. Returns the
 * length written; out is always terminated. A line longer than
 * BIRD_REPORT_LINE becomes one notice. */
static size_t bird_redact(const char *in, char *out, size_t size)
{
    size_t n = 0, i = 0, len = strlen(in);
    if (!size)
        return 0;
    if (len > BIRD_REPORT_LINE) {
        static const char notice[] = "<long line left out>";
        n = bird_put(out, size, 0, notice, sizeof notice - 1);
        out[n] = 0;
        return n;
    }
    while (in[i]) {
        size_t m;
        int to_end;
        if ((m = bird_private_dir(in, i))) {
            /* Keep the folder, and a ROMS system folder like "gba/". */
            n = bird_put(out, size, n, in + i, m + 1);
            i += m + 1;
            if (m == 4 && bird_lower((unsigned char)in[i - 5]) == 'r' &&
                bird_lower((unsigned char)in[i - 4]) == 'o' &&
                bird_lower((unsigned char)in[i - 3]) == 'm') {
                size_t s = 0;
                while (s <= 20 && (bird_alnum(in[i + s]) || in[i + s] == '_' ||
                                   in[i + s] == '-' || in[i + s] == '+'))
                    s++;
                if (s && s <= 20 && in[i + s] == '/' && !bird_ends_path(in + i + s + 1)) {
                    n = bird_put(out, size, n, in + i, s + 1);
                    i += s + 1;
                }
            }
            size_t end = i, dot = 0;
            while (!bird_ends_path(in + end)) {
                if (in[end] == '/')
                    dot = 0;
                else if (in[end] == '.')
                    dot = end;
                end++;
            }
            n = bird_put(out, size, n, BIRD_PRIVATE, sizeof BIRD_PRIVATE - 1);
            if (dot && end - dot >= 2 && end - dot <= 9) {
                size_t k = dot + 1;
                while (k < end && bird_alnum(in[k]))
                    k++;
                if (k == end)
                    n = bird_put(out, size, n, in + dot, end - dot);
            }
            i = end;
        } else if ((m = bird_private_word(in, i, &to_end))) {
            n = bird_put(out, size, n, in + i, m);
            i += m;
            while (in[i] && in[i] != '\n' &&
                   (to_end || !(in[i] == ' ' || in[i] == '\t' || in[i] == '"' ||
                                in[i] == '\'' || in[i] == ',' || in[i] == ';')))
                i++;
            n = bird_put(out, size, n, BIRD_PRIVATE, sizeof BIRD_PRIVATE - 1);
        } else if (bird_mac(in, i)) {
            n = bird_put(out, size, n, "XX:XX:XX:XX:XX:XX", 17);
            i += 17;
        } else if ((m = bird_ipv6(in, i))) {
            n = bird_put(out, size, n, "<ip>", 4);
            i += m;
        } else if ((m = bird_ipv4(in, i))) {
            n = bird_put(out, size, n, "<ip>", 4);
            i += m;
        } else {
            n = bird_put(out, size, n, in + i, 1);
            i++;
        }
    }
    out[n] = 0;
    return n;
}

/* Text that comes from a file name or a device: keep only plain characters,
 * so nothing unexpected reaches the report. */
static void bird_plain(char *to, size_t size, const char *from)
{
    size_t n = 0;
    for (; *from && n + 1 < size; from++)
        to[n++] = bird_alnum(*from) || strchr(" ._+-", *from) ? *from : '?';
    to[n] = 0;
}

#endif
