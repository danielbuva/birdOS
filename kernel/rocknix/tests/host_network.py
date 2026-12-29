#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""host_network.py PROGRAM...: runs it with ports, abstract sockets and connections of
its own, and only its own 127.0.0.1. Needs root on Linux."""
import fcntl
import os
import socket
import struct
import sys

SIOCSIFFLAGS, IFF_UP = 0x8914, 1


def leave():
    """This process and what it starts from now on see an empty network."""
    os.unshare(os.CLONE_NEWNET)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        fcntl.ioctl(s, SIOCSIFFLAGS, struct.pack("16sH14x", b"lo", IFF_UP))


if __name__ == "__main__":
    leave()
    os.execvp(sys.argv[1], sys.argv[1:])
