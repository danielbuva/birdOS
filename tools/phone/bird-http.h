/* Just enough HTTP/1.1 for one page on one handheld (docs/TRANSFER.md).
 *
 * One process, one poll, eight connections. It answers only on the address it
 * was given and only to that name, so another web page can't reach it through
 * a name of its own (DNS rebinding). */
#ifndef BIRD_HTTP_H
#define BIRD_HTTP_H
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sendfile.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include "bird-seal.h"

#define HTTP_CONNS 8
#define HTTP_HEAD 8192
#define HTTP_IDLE 60      /* seconds a silent connection may stay */
#define HTTP_TEXT (4U << 20) /* the longest question, a list of names */
#define HTTP_PIECE (256U << 10)

struct http;
struct http_conn {
    int fd;
    int64_t until;
    char head[HTTP_HEAD + 1];
    size_t head_size;
    bool reading_body, closing;
    char method[8], path[2048], proof[80], body_hash[65];
    uint64_t length, left;
    /* A short body is collected in text. A long one goes to stream piece by piece. */
    char *text;
    size_t text_size;
    void *stream;
    /* The answer: bytes, then perhaps a file. */
    char *out;
    size_t out_size, out_room, out_at;
    bool out_failed;
    int file;
    uint64_t file_left;
};

struct http {
    int listener;
    char host[32]; /* what the Host line must say */
    struct http_conn conns[HTTP_CONNS];
    struct seal *seal;
    /* Decides about a request whose head is in. True: its body goes to on_piece. */
    bool (*on_head)(struct http *, struct http_conn *);
    void (*on_piece)(struct http *, struct http_conn *, const char *, size_t);
    void (*on_request)(struct http *, struct http_conn *);
    void (*on_gone)(struct http *, struct http_conn *); /* the connection broke with a stream open */
};

static int64_t http_now(void)
{
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return now.tv_sec;
}

static void http_add(struct http_conn *conn, const void *data, size_t n)
{
    if (conn->out_size + n > conn->out_room) {
        size_t room = (conn->out_size + n) * 2 + 512;
        char *more = realloc(conn->out, room);
        if (!more) {
            conn->out_failed = true;
            return;
        }
        conn->out = more;
        conn->out_room = room;
    }
    memcpy(conn->out + conn->out_size, data, n);
    conn->out_size += n;
}

static void __attribute__((format(printf, 2, 3))) http_addf(struct http_conn *conn, const char *format, ...)
{
    char line[2 * 1024 + 256];
    va_list args;
    va_start(args, format);
    int n = vsnprintf(line, sizeof(line), format, args);
    va_end(args);
    if (n >= 0 && n < (int)sizeof(line))
        http_add(conn, line, (size_t)n);
    else
        conn->out_failed = true;
}

/* The head of an answer. extra holds whole lines ending in \r\n. */
static void http_answer(struct http_conn *conn, const char *status, const char *type, uint64_t length, const char *extra)
{
    http_addf(conn,
              "HTTP/1.1 %s\r\nContent-Type: %s\r\nContent-Length: %llu\r\n"
              "Cache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n"
              "Referrer-Policy: no-referrer\r\nCross-Origin-Resource-Policy: same-origin\r\n%s%s\r\n",
              status, type, (unsigned long long)length, conn->closing ? "Connection: close\r\n" : "", extra);
}

static void http_say(struct http_conn *conn, const char *status, const char *text)
{
    http_answer(conn, status, "text/plain; charset=utf-8", strlen(text), "");
    http_add(conn, text, strlen(text));
}

static void http_drop(struct http *http, struct http_conn *conn)
{
    if (conn->stream && http->on_gone)
        http->on_gone(http, conn);
    if (conn->file >= 0)
        close(conn->file);
    close(conn->fd);
    free(conn->text);
    free(conn->out);
    memset(conn, 0, sizeof(*conn));
    conn->fd = conn->file = -1;
}

static bool http_start(struct http *http, const char *address, int port)
{
    struct sockaddr_in at = {.sin_family = AF_INET, .sin_port = htons((uint16_t)port)};
    int on = 1;
    for (int i = 0; i < HTTP_CONNS; i++)
        http->conns[i].fd = http->conns[i].file = -1;
    http->listener = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (http->listener < 0 || inet_pton(AF_INET, address, &at.sin_addr) != 1)
        return false;
    setsockopt(http->listener, SOL_SOCKET, SO_REUSEADDR, &on, sizeof(on));
    if (bind(http->listener, (struct sockaddr *)&at, sizeof(at)) || listen(http->listener, 16))
        return false;
    socklen_t size = sizeof(at);
    getsockname(http->listener, (struct sockaddr *)&at, &size);
    port = ntohs(at.sin_port);
    snprintf(http->host, sizeof(http->host), port == 80 ? "%s" : "%s:%d", address, port);
    return true;
}

static void http_stop(struct http *http)
{
    for (int i = 0; i < HTTP_CONNS; i++)
        if (http->conns[i].fd >= 0)
            http_drop(http, &http->conns[i]);
    close(http->listener);
}

/* Ends the connection after this answer: what follows can't be trusted. */
static void http_refuse(struct http_conn *conn, const char *status, const char *text)
{
    conn->closing = true;
    conn->left = 0;
    http_say(conn, status, text);
}

/* The value of one header line, or NULL. Two of the same name are refused by the caller. */
static char *http_header(char *head, const char *name, int *count)
{
    char *found = NULL;
    size_t n = strlen(name);
    *count = 0;
    for (char *line = head; line; line = strchr(line, '\n')) {
        if (*line == '\n')
            line++;
        if (!strncasecmp(line, name, n) && line[n] == ':') {
            found = line + n + 1;
            found += strspn(found, " \t");
            ++*count;
        }
    }
    return found;
}

static bool http_copy_header(char *head, const char *name, char *out, size_t room)
{
    int count;
    char *value = http_header(head, name, &count);
    size_t n = value ? strcspn(value, "\r\n") : 0;
    while (n && (value[n - 1] == ' ' || value[n - 1] == '\t'))
        n--;
    out[0] = 0;
    if (count > 1 || n >= room)
        return false;
    if (value)
        memcpy(out, value, n);
    out[n] = 0;
    return true;
}

/* What a proof covers. A page elsewhere can't make one, so it needs no cookie. */
static bool http_proven(struct http *http, struct http_conn *conn)
{
    char what[2400];
    int n = snprintf(what, sizeof(what), "%s\n%s\n%llu\n%s", conn->method, conn->path,
                     (unsigned long long)conn->length, conn->body_hash);
    return n > 0 && n < (int)sizeof(what) && seal_check(http->seal, conn->proof, what);
}

/* One full head is in: head[0..size), ending in an empty line. */
static void http_head(struct http *http, struct http_conn *conn, size_t size)
{
    char host[64], length[24], expect[32], coding[32], origin[96], version[12], *end;
    int at = 0;
    conn->head[size - 1] = 0;
    conn->length = conn->left = 0;
    conn->reading_body = false;
    if (strlen(conn->head) != size - 1 ||
        sscanf(conn->head, "%7[A-Z] %2047[!-~] HTTP/1.%1[01]%n", conn->method, conn->path, version, &at) != 3 ||
        conn->head[at] != '\r' || conn->path[0] != '/' ||
        !http_copy_header(conn->head, "Host", host, sizeof(host)) ||
        !http_copy_header(conn->head, "Content-Length", length, sizeof(length)) ||
        !http_copy_header(conn->head, "Expect", expect, sizeof(expect)) ||
        !http_copy_header(conn->head, "Transfer-Encoding", coding, sizeof(coding)) ||
        !http_copy_header(conn->head, "Origin", origin, sizeof(origin)) ||
        !http_copy_header(conn->head, "X-Bird", conn->proof, sizeof(conn->proof)) ||
        !http_copy_header(conn->head, "X-Body", conn->body_hash, sizeof(conn->body_hash))) {
        http_refuse(conn, "400 Bad Request", "bad request");
        return;
    }
    if (version[0] == '0')
        conn->closing = true;
    if (strcmp(host, http->host) ||
        (*origin && (strncmp(origin, "http://", 7) || strcmp(origin + 7, http->host)))) {
        http_refuse(conn, "421 Misdirected Request", "wrong address");
        return;
    }
    if (*coding) {
        http_refuse(conn, "411 Length Required", "say the length");
        return;
    }
    if (*length) {
        errno = 0;
        conn->length = strtoull(length, &end, 10);
        if (*end || errno || length[0] < '0' || length[0] > '9') {
            http_refuse(conn, "400 Bad Request", "bad length");
            return;
        }
    }
    conn->left = conn->length;
    if (!http->on_head(http, conn)) {
        if (conn->out_size) /* refused already */
            return;
        if (conn->length > HTTP_TEXT) {
            http_refuse(conn, "413 Content Too Large", "too long");
            return;
        }
        conn->text = malloc((size_t)conn->length + 1);
        conn->text_size = 0;
        if (!conn->text) {
            http_refuse(conn, "503 Service Unavailable", "no memory");
            return;
        }
    }
    conn->reading_body = true;
    if (!strcasecmp(expect, "100-continue"))
        http_add(conn, "HTTP/1.1 100 Continue\r\n\r\n", 25);
}

static void http_body(struct http *http, struct http_conn *conn, const char *data, size_t n)
{
    conn->left -= n;
    if (!conn->text)
        http->on_piece(http, conn, data, n);
    else {
        memcpy(conn->text + conn->text_size, data, n);
        conn->text_size += n;
    }
}

/* Take what is in the head buffer as far as it goes. */
static void http_advance(struct http *http, struct http_conn *conn)
{
    for (;;) {
        if (conn->out_at < conn->out_size || conn->file >= 0)
            return; /* the last answer goes first */
        if (!conn->reading_body) {
            char *end;
            conn->head[conn->head_size] = 0;
            if (conn->closing || !(end = strstr(conn->head, "\r\n\r\n"))) {
                if (conn->head_size == HTTP_HEAD)
                    http_refuse(conn, "431 Request Header Fields Too Large", "too long");
                return;
            }
            size_t size = (size_t)(end - conn->head) + 4;
            char rest[HTTP_HEAD];
            size_t more = conn->head_size - size;
            memcpy(rest, conn->head + size, more);
            http_head(http, conn, size);
            memcpy(conn->head, rest, more);
            conn->head_size = more;
            if (!conn->reading_body)
                return;
        }
        size_t take = conn->head_size < conn->left ? conn->head_size : (size_t)conn->left;
        if (take) {
            http_body(http, conn, conn->head, take);
            conn->head_size -= take;
            memmove(conn->head, conn->head + take, conn->head_size);
        }
        if (conn->left || !conn->reading_body) /* more to come, or refused half way */
            return;
        conn->reading_body = false;
        if (conn->text)
            conn->text[conn->text_size] = 0;
        http->on_request(http, conn);
        free(conn->text);
        conn->text = NULL;
    }
}

static void http_send(struct http *http, struct http_conn *conn)
{
    while (conn->out_at < conn->out_size) {
        ssize_t n = send(conn->fd, conn->out + conn->out_at, conn->out_size - conn->out_at,
                         MSG_NOSIGNAL | (conn->file >= 0 ? MSG_MORE : 0));
        if (n < 0 && errno == EINTR)
            continue;
        if (n < 0 && errno != EAGAIN)
            conn->out_failed = true;
        if (n <= 0)
            return;
        conn->out_at += (size_t)n;
        conn->until = http_now() + HTTP_IDLE;
    }
    conn->out_at = conn->out_size = 0;
    while (conn->file >= 0 && conn->file_left) {
        ssize_t n = sendfile(conn->fd, conn->file, NULL, conn->file_left < HTTP_PIECE ? (size_t)conn->file_left : HTTP_PIECE);
        if (n < 0 && errno == EINTR)
            continue;
        if (n < 0 && errno == EAGAIN)
            return;
        if (n <= 0) {
            conn->out_failed = true; /* shorter than promised */
            return;
        }
        conn->file_left -= (uint64_t)n;
        conn->until = http_now() + HTTP_IDLE;
    }
    if (conn->file >= 0) {
        close(conn->file);
        conn->file = -1;
    }
    if (conn->closing && !conn->reading_body) {
        /* Say goodbye properly, or the other side may lose the answer. */
        char rest[4096];
        shutdown(conn->fd, SHUT_WR);
        while (recv(conn->fd, rest, sizeof(rest), MSG_DONTWAIT) > 0)
            ;
        http_drop(http, conn);
        return;
    }
    http_advance(http, conn);
}

static void http_receive(struct http *http, struct http_conn *conn)
{
    static char piece[HTTP_PIECE];
    bool body = conn->reading_body && !conn->head_size;
    size_t room = body ? sizeof(piece) : HTTP_HEAD - conn->head_size;
    if (body && conn->left < room)
        room = (size_t)conn->left;
    ssize_t n = recv(conn->fd, body ? piece : conn->head + conn->head_size, room, 0);
    if (n < 0 && (errno == EINTR || errno == EAGAIN))
        return;
    if (n <= 0) {
        http_drop(http, conn);
        return;
    }
    conn->until = http_now() + HTTP_IDLE;
    if (body)
        http_body(http, conn, piece, (size_t)n);
    else
        conn->head_size += (size_t)n;
    http_advance(http, conn);
}

/* Fills set with what to wait for: one entry for the door, one a connection. */
static void http_wait(struct http *http, struct pollfd set[HTTP_CONNS + 1])
{
    set[HTTP_CONNS] = (struct pollfd){.fd = http->listener, .events = POLLIN};
    for (int i = 0; i < HTTP_CONNS; i++) {
        struct http_conn *conn = &http->conns[i];
        bool sending = conn->out_at < conn->out_size || conn->file >= 0;
        set[i] = (struct pollfd){.fd = conn->fd, .events = sending ? POLLOUT : POLLIN};
    }
}

static void http_run(struct http *http, const struct pollfd set[HTTP_CONNS + 1])
{
    int64_t now = http_now();
    for (int i = 0; i < HTTP_CONNS; i++) {
        struct http_conn *conn = &http->conns[i];
        if (conn->fd < 0 || conn->fd != set[i].fd)
            continue;
        if (set[i].revents & POLLOUT)
            http_send(http, conn);
        else if (set[i].revents)
            http_receive(http, conn);
        /* Most answers leave at once, without another round. */
        if (conn->fd >= 0 && !conn->out_failed && (conn->out_at < conn->out_size || conn->file >= 0))
            http_send(http, conn);
        if (conn->fd >= 0 && (conn->out_failed || now > conn->until))
            http_drop(http, conn);
    }
    if (set[HTTP_CONNS].revents & POLLIN) {
        int fd = accept4(http->listener, NULL, NULL, SOCK_NONBLOCK | SOCK_CLOEXEC), on = 1;
        struct http_conn *free_one = NULL;
        for (int i = 0; i < HTTP_CONNS; i++) {
            struct http_conn *conn = &http->conns[i];
            if (conn->fd < 0 || (!conn->reading_body && !conn->out_size && conn->file < 0 &&
                                 (!free_one || (free_one->fd >= 0 && conn->until < free_one->until))))
                if (!free_one || free_one->fd >= 0)
                    free_one = conn;
        }
        if (fd >= 0 && !free_one)
            close(fd);
        else if (fd >= 0) {
            if (free_one->fd >= 0)
                http_drop(http, free_one);
            setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &on, sizeof(on));
            free_one->fd = fd;
            free_one->until = now + HTTP_IDLE;
        }
    }
}

/* %41 and friends, in place. False on a broken one or a hidden zero. */
__attribute__((unused)) static bool http_unescape(char *text)
{
    char *out = text;
    for (; *text; text++, out++) {
        unsigned value;
        *out = *text;
        if (*text != '%')
            continue;
        if (strspn(text + 1, "0123456789abcdefABCDEF") < 2 || sscanf(text + 1, "%2x", &value) != 1 || !value)
            return false;
        *out = (char)value;
        text += 2;
    }
    *out = 0;
    return true;
}
#endif
