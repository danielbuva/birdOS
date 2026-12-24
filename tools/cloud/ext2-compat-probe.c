/* Ordinary metadata/readback probe for disposable ext2 QEMU files only. */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <sys/xattr.h>
#include <unistd.h>

static const char *path = "/data/acl-file";
static const char content[] = "bird-old-card\n";
static const char value[] = "bird-attribute";
/* Linux little-endian POSIX ACL v2: owner rw, named uid 1001 r, group
 * no access, mask r, other no access. Non-trivial ACL stays on disk. */
static const struct {
    uint32_t version;
    struct { uint16_t tag, perm; uint32_t id; } entries[5];
} acl = { 2, {{1,6,UINT32_MAX}, {2,4,1001}, {4,0,UINT32_MAX},
              {16,4,UINT32_MAX}, {32,0,UINT32_MAX}} };

static void require(int ok, const char *what) {
    if (!ok) { perror(what); exit(1); }
}
static void read_data(void) {
    char data[sizeof(content)] = {0};
    int fd = open(path, O_RDONLY);
    require(fd >= 0, "open content");
    require(read(fd, data, sizeof(data)) == (ssize_t)(sizeof(content)-1) &&
            !memcmp(data, content, sizeof(content)-1), "read content");
    require(!close(fd), "close content");
}
static void identities(uid_t uid, int writable) {
    pid_t pid = fork();
    require(pid >= 0, "fork ordinary ACL check");
    if (!pid) {
        require(!setgid(uid) && !setuid(uid), "drop guest identity");
        if (uid == 1001) {
            read_data();
            if (writable) {
                int fd = open(path, O_WRONLY);
                require(fd < 0 && errno == EACCES, "named reader cannot write");
            }
        } else {
            int fd = open(path, O_RDONLY);
            require(fd < 0 && errno == EACCES, "other guest identity denied");
        }
        _exit(0);
    }
    int status;
    require(waitpid(pid, &status, 0) == pid && WIFEXITED(status) &&
            WEXITSTATUS(status) == 0, "guest identity result");
}
int main(int argc, char **argv) {
    require(argc == 2 && (!strcmp(argv[1], "create") ||
            !strcmp(argv[1], "verify")), "probe mode");
    int create = !strcmp(argv[1], "create");
    if (create) {
        int fd = open(path, O_WRONLY|O_CREAT|O_EXCL, 0600);
        require(fd >= 0, "create ext2 file");
        require(write(fd, content, sizeof(content)-1) == sizeof(content)-1, "write");
        require(!setxattr(path, "user.bird", value, sizeof(value)-1, 0), "set user xattr");
        require(!setxattr(path, "system.posix_acl_access", &acl, sizeof(acl), 0), "set ACL");
        require(!fsync(fd) && !close(fd), "sync file");
        fd = open("/data", O_RDONLY|O_DIRECTORY);
        require(fd >= 0 && !fsync(fd) && !close(fd), "sync parent");
    }
    struct stat st;
    require(!stat(path, &st) && (st.st_mode & 0777) == 0640, "ACL-derived permissions");
    char got[64];
    require(getxattr(path, "user.bird", got, sizeof(got)) == sizeof(value)-1 &&
            !memcmp(got, value, sizeof(value)-1), "read user xattr");
    require(getxattr(path, "system.posix_acl_access", got, sizeof(got)) == sizeof(acl) &&
            !memcmp(got, &acl, sizeof(acl)), "read extended ACL");
    read_data();
    identities(1001, create);
    identities(1002, create);
    puts("ext2 metadata probe PASS");
    return 0;
}
