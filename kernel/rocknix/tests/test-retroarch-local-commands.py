#!/usr/bin/env python3
"""RetroArch takes commands only from this handheld (docs/NETPLAY.md).

Its command port has no password. The call that opens it is taken from both
sides of bird-local.patch, compiled and asked where it listens."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
cc = shutil.which("clang") or shutil.which("cc")
if not cc:
    print("SKIP: needs a C compiler")
    sys.exit(77)

PROGRAM = r"""
#include <arpa/inet.h>
#include <netdb.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <unistd.h>
#define SOCKET_TYPE_DATAGRAM SOCK_DGRAM
/* as in libretro-common/net/net_socket.c */
static int socket_init(void **address, unsigned short port, const char *server, int type, int family)
{
    char text[6];
    struct addrinfo hints = { .ai_family = family, .ai_socktype = type }, **found = (struct addrinfo **)address;
    if (!server)
        hints.ai_flags = AI_PASSIVE;
    snprintf(text, sizeof(text), "%hu", port);
    hints.ai_flags |= AI_NUMERICSERV;
    if (getaddrinfo(server, text, &hints, found))
        return -1;
    return socket((*found)->ai_family, (*found)->ai_socktype, (*found)->ai_protocol);
}
int main(void)
{
    struct addrinfo *res = NULL;
    struct sockaddr_in at;
    socklen_t size = sizeof(at);
    unsigned short port = 0;
    int CALL
    if (fd < 0 || bind(fd, res->ai_addr, res->ai_addrlen) || getsockname(fd, (struct sockaddr *)&at, &size))
        return 1;
    puts(inet_ntoa(at.sin_addr));
    return 0;
}
"""


def listens(lines):
    text = "\n".join(lines)
    start = text.index("fd = socket_init(")
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp, "port.c")
        source.write_text(PROGRAM.replace("CALL", "    int " + text[start:text.index(";", start) + 1]))
        subprocess.run([cc, "-D_GNU_SOURCE", "-o", Path(tmp, "port"), source], check=True)
        return subprocess.run([Path(tmp, "port")], check=True, text=True, capture_output=True).stdout.strip()


hunk = (ROOT/"tools/system/bird-local.patch").read_text().splitlines()[3:]
assert listens([line[1:] for line in hunk if line[:1] != "+"]) == "0.0.0.0", "upstream has changed: look again"
assert listens([line[1:] for line in hunk if line[:1] != "-"]) == "127.0.0.1"
recipe = (ROOT/"tools/system/apps.sh").read_text()
assert 'recipe_git_apply "$recipe/bird-local.patch"' in recipe
print("RetroArch's command port is this handheld's own")
